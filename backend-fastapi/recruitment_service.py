import sqlite3
from errors import ApiError
import store


def apply(actor_id, post_id):
    try:
        with store.transaction() as db:
            post = store.get_post(post_id, db)
            if post is None:
                raise ApiError(404, "NOT_FOUND", "모집글이 없습니다.")
            if post["authorId"] == actor_id:
                raise ApiError(
                    403,
                    "FORBIDDEN",
                    "모집자는 본인 모집글에 지원할 수 없습니다.",
                )
            if post["status"] != "OPEN":
                raise ApiError(
                    409,
                    "RECRUITMENT_CLOSED",
                    "마감된 모집글입니다.",
                )

            duplicate = db.execute(
                """
                SELECT 1
                FROM applications
                WHERE post_id=? AND applicant_id=?
                """,
                (post_id, actor_id),
            ).fetchone()
            if duplicate:
                raise ApiError(
                    409,
                    "ALREADY_APPLIED",
                    "이미 지원한 모집글입니다.",
                )

            application = store.create_application(post_id, actor_id, db)
        return application
    except sqlite3.IntegrityError:
        raise ApiError(
            409,
            "ALREADY_APPLIED",
            "이미 지원한 모집글입니다.",
        ) from None


def decide(actor_id, application_id, decision):
    if decision not in ("ACCEPTED", "REJECTED"):
        raise ApiError(
            400,
            "BAD_INPUT",
            "decision은 ACCEPTED 또는 REJECTED여야 합니다.",
        )

    with store.transaction() as db:
        application = store.get_application(application_id, db)
        if application is None:
            raise ApiError(404, "NOT_FOUND", "지원 내역이 없습니다.")

        post = store.get_post(application["postId"], db)
        if post is None:
            raise ApiError(404, "NOT_FOUND", "모집글이 없습니다.")
        if post["authorId"] != actor_id:
            raise ApiError(
                403,
                "FORBIDDEN",
                "모집자만 지원을 처리할 수 있습니다.",
            )
        if application["status"] != "PENDING":
            raise ApiError(
                409,
                "INVALID_STATE",
                "대기 중인 지원만 처리할 수 있습니다.",
            )
        if post["status"] != "OPEN":
            raise ApiError(
                409,
                "RECRUITMENT_CLOSED",
                "마감된 모집글의 지원은 처리할 수 없습니다.",
            )

        if decision == "ACCEPTED":
            accepted = store.count_accepted(post["id"], db)
            if accepted >= post["capacity"]:
                raise ApiError(
                    409,
                    "CAPACITY_FULL",
                    "모집 인원이 가득 찼습니다.",
                )

        updated_application = store.set_application_status(
            application_id,
            decision,
            db,
        )
        auto_closed = False

        if decision == "ACCEPTED":
            if store.count_accepted(post["id"], db) >= post["capacity"]:
                store.close_post(post["id"], db)
                store.reject_pending(post["id"], db)
                auto_closed = True

        updated_post = store.get_post(post["id"], db)
        return {
            "application": updated_application,
            "post": updated_post,
            "autoClosed": auto_closed,
        }


def cancel(actor_id, application_id):
    with store.transaction() as db:
        application = store.get_application(application_id, db)
        if application is None:
            raise ApiError(404, "NOT_FOUND", "지원 내역이 없습니다.")
        if application["applicantId"] != actor_id:
            raise ApiError(
                403,
                "FORBIDDEN",
                "본인의 지원만 취소할 수 있습니다.",
            )
        if application["status"] != "PENDING":
            raise ApiError(
                409,
                "INVALID_STATE",
                "대기 중인 지원만 취소할 수 있습니다.",
            )

        return store.set_application_status(
            application_id,
            "CANCELLED",
            db,
        )


def close(actor_id, post_id):
    with store.transaction() as db:
        post = store.get_post(post_id, db)
        if post is None:
            raise ApiError(404, "NOT_FOUND", "모집글이 없습니다.")
        if post["authorId"] != actor_id:
            raise ApiError(
                403,
                "FORBIDDEN",
                "모집자만 모집글을 마감할 수 있습니다.",
            )
        if post["status"] != "OPEN":
            raise ApiError(
                409,
                "INVALID_STATE",
                "이미 마감된 모집글입니다.",
            )

        store.close_post(post_id, db)
        store.reject_pending(post_id, db)
        return store.get_post(post_id, db)
