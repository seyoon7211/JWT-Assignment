from dotenv import load_dotenv

load_dotenv()
import os
import re
import sqlite3
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from errors import ApiError
from users import create_account, find_public, verify_credentials
from auth import issue_token, current_user_id, assert_owner
from recruitment_service import apply as apply_to_post
from recruitment_service import decide as decide_application
from recruitment_service import cancel as cancel_application
from recruitment_service import close as close_recruitment
import store

app = FastAPI(title="게임 팀원 모집 서비스")


@app.exception_handler(ApiError)
async def handle_error(request, exc):
    return JSONResponse(
        status_code=exc.status,
        content=dict(code=exc.code, message=exc.message),
        headers={"WWW-Authenticate": "Bearer"} if exc.status == 401 else None,
    )


async def fields(request, limits):
    try:
        body = await request.json()
    except (ValueError, UnicodeError):
        raise ApiError(400, "BAD_INPUT", "올바른 JSON을 보내세요.")

    if not isinstance(body, dict) or set(body) - set(limits):
        raise ApiError(400, "BAD_INPUT", "허용된 JSON 필드만 보내세요.")

    result = {}
    for key, limit in limits.items():
        value = body.get(key)
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value.strip()) > limit
        ):
            raise ApiError(400, "BAD_INPUT", f"{key} 입력을 확인하세요.")
        result[key] = value if key == "password" else value.strip()

    return result


def post_id(value):
    if not re.fullmatch(r"[1-9][0-9]*", value) or int(value) > 9007199254740991:
        raise ApiError(400, "BAD_INPUT", "ID는 양의 정수여야 합니다.")
    return int(value)


def existing(value):
    post = store.get_post(value)
    if not post:
        raise ApiError(404, "NOT_FOUND", "모집글이 없습니다.")
    return post


async def recruitment_fields(request):
    try:
        body = await request.json()
    except (ValueError, UnicodeError):
        raise ApiError(400, "BAD_INPUT", "올바른 JSON을 보내세요.")

    allowed = {"title", "content", "capacity"}
    required = {"title", "content"}
    if (
        not isinstance(body, dict)
        or not required.issubset(body)
        or set(body) - allowed
    ):
        raise ApiError(
            400,
            "BAD_INPUT",
            "title, content, capacity만 보내세요.",
        )

    title = body["title"]
    content = body["content"]
    capacity = body.get("capacity", 1)

    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 100:
        raise ApiError(400, "BAD_INPUT", "제목은 1~100자로 입력하세요.")
    if (
        not isinstance(content, str)
        or not content.strip()
        or len(content.strip()) > 5000
    ):
        raise ApiError(400, "BAD_INPUT", "내용은 1~5000자로 입력하세요.")
    if type(capacity) is not int or not 1 <= capacity <= 100:
        raise ApiError(
            400,
            "BAD_INPUT",
            "capacity는 1~100의 정수여야 합니다.",
        )

    return {
        "title": title.strip(),
        "content": content.strip(),
        "capacity": capacity,
    }


@app.get("/api/health")
def health():
    return dict(status="ok", stack="fastapi")


@app.post("/api/auth/register")
async def register(request: Request):
    data = await fields(
        request,
        dict(name=80, email=254, password=128),
    )
    email = data["email"].lower()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ApiError(400, "BAD_INPUT", "이메일 형식을 확인하세요.")
    if len(data["password"]) < 8:
        raise ApiError(400, "BAD_INPUT", "비밀번호는 8자 이상이어야 합니다.")

    try:
        user = create_account(data["name"], email, data["password"])
    except sqlite3.IntegrityError:
        raise ApiError(
            409,
            "EMAIL_EXISTS",
            "이미 등록된 이메일입니다.",
        ) from None

    return JSONResponse(status_code=201, content=user)


@app.post("/api/auth/login")
async def login(request: Request):
    data = await fields(
        request,
        dict(email=254, password=128),
    )
    data["email"] = data["email"].lower()
    user = verify_credentials(**data)

    if not user:
        raise ApiError(
            401,
            "INVALID_CREDENTIALS",
            "이메일 또는 비밀번호를 확인하세요.",
        )

    return dict(
        accessToken=issue_token(user),
        expiresIn=int(os.getenv("TOKEN_TTL", "90")),
        user=user,
    )


@app.get("/api/me")
def me(request: Request):
    user = find_public(current_user_id(request))
    if not user:
        raise ApiError(401, "INVALID_TOKEN", "사용자를 확인할 수 없습니다.")
    return user


@app.get("/api/posts")
def list_posts():
    return store.list_posts()


@app.get("/api/posts/{id}")
def get_post(id: str):
    return existing(post_id(id))


@app.post("/api/posts", status_code=201)
async def create(request: Request):
    user_id = current_user_id(request)
    data = await recruitment_fields(request)
    post = store.create_post(data, user_id)
    return JSONResponse(
        status_code=201,
        content=post,
        headers={"Location": f"/api/posts/{post['id']}"},
    )


@app.put("/api/posts/{id}")
async def update(id: str, request: Request):
    user_id = current_user_id(request)
    pid = post_id(id)
    post = existing(pid)
    assert_owner(user_id, post["authorId"])
    data = await fields(request, dict(title=100, content=5000))
    return store.update_post(pid, data)


@app.delete("/api/posts/{id}", status_code=204)
def delete(id: str, request: Request):
    user_id = current_user_id(request)
    pid = post_id(id)
    post = existing(pid)
    assert_owner(user_id, post["authorId"])
    store.delete_post(pid)
    return Response(status_code=204)


@app.get("/api/applications/mine")
def my_applications(request: Request):
    user_id = current_user_id(request)
    return store.list_my_applications(user_id)


@app.get("/api/posts/{id}/applications")
def post_applications(id: str, request: Request):
    user_id = current_user_id(request)
    post = existing(post_id(id))
    assert_owner(user_id, post["authorId"])
    return store.list_post_applications(post["id"])


@app.post("/api/posts/{id}/applications", status_code=201)
def apply(id: str, request: Request):
    user_id = current_user_id(request)
    application = apply_to_post(user_id, post_id(id))
    return JSONResponse(status_code=201, content=application)


@app.post("/api/applications/{id}/decision")
async def decide(id: str, request: Request):
    user_id = current_user_id(request)
    data = await fields(request, dict(decision=8))
    result = decide_application(
        user_id,
        post_id(id),
        data["decision"].upper(),
    )
    return result


@app.post("/api/applications/{id}/cancel")
def cancel(id: str, request: Request):
    user_id = current_user_id(request)
    return cancel_application(user_id, post_id(id))


@app.post("/api/posts/{id}/close")
def close(id: str, request: Request):
    user_id = current_user_id(request)
    return close_recruitment(user_id, post_id(id))
