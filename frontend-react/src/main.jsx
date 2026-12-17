import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, login, register, getSession, clearSession, canEdit } from "./api";
import "./style.css";

const statusNames = {
  OPEN: "모집 중",
  CLOSED: "마감",
  PENDING: "검토 대기",
  ACCEPTED: "승인",
  REJECTED: "거절",
  CANCELLED: "지원 취소",
};

function App() {
  const [posts, setPosts] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [applications, setApplications] = useState([]);
  const [myApplications, setMyApplications] = useState([]);
  const [user, setUser] = useState(getSession().user);
  const [message, setMessage] = useState("모집글을 불러오는 중입니다.");
  const [busy, setBusy] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [email, setEmail] = useState("alice@class.test");
  const [password, setPassword] = useState("Classroom!2026");
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [capacity, setCapacity] = useState("2");
  const [editingId, setEditingId] = useState(null);

  const selected = useMemo(
    () => posts.find((post) => post.id === selectedId) || null,
    [posts, selectedId],
  );

  const myApplication = myApplications.find(
    (application) => application.postId === selectedId,
  );

  async function refreshPosts() {
    const data = await api.list();
    setPosts(data);
    return data;
  }

  async function refreshMyApplications() {
    if (!getSession().accessToken) {
      setMyApplications([]);
      return [];
    }
    const data = await api.myApplications();
    setMyApplications(data);
    return data;
  }

  async function run(action, successMessage) {
    setBusy(true);
    try {
      await action();
      if (successMessage) setMessage(successMessage);
    } catch (error) {
      setMessage(error.message || "요청을 처리하지 못했습니다.");
      if (error.status === 401) {
        setUser(null);
        setMyApplications([]);
        setApplications([]);
      }
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    refreshPosts()
      .then(() => setMessage("모집글을 불러왔습니다."))
      .catch((error) => setMessage(error.message));
  }, []);

  function resetForm() {
    setTitle("");
    setContent("");
    setCapacity("2");
    setEditingId(null);
  }

  async function submitAuth(event) {
    event.preventDefault();

    const cleanName = name.trim();
    const cleanEmail = email.trim();

    if (registering && !cleanName) {
      setMessage("이름을 입력해 주세요.");
      return;
    }
    if (registering && cleanName.length > 80) {
      setMessage("이름은 80자 이내로 입력해 주세요.");
      return;
    }
    if (!cleanEmail) {
      setMessage("이메일을 입력해 주세요.");
      return;
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail)) {
      setMessage("올바른 이메일 주소를 입력해 주세요.");
      return;
    }
    if (!password) {
      setMessage("비밀번호를 입력해 주세요.");
      return;
    }
    if (registering && password.length < 8) {
      setMessage("비밀번호는 8자 이상 입력해 주세요.");
      return;
    }

    await run(async () => {
      if (registering) {
        await register(cleanName, cleanEmail, password);
      }
      const loggedInUser = await login(cleanEmail, password);
      setUser(loggedInUser);
      await Promise.all([refreshPosts(), refreshMyApplications()]);
      setApplications([]);
    }, registering ? "회원가입 후 로그인했습니다." : "로그인했습니다.");
  }

  async function submitPost(event) {
    event.preventDefault();

    if (!user) {
      setMessage("모집글을 작성하려면 로그인해 주세요.");
      return;
    }

    const cleanTitle = title.trim();
    const cleanContent = content.trim();

    if (!cleanTitle) {
      setMessage("프로젝트 이름을 입력해 주세요.");
      return;
    }
    if (cleanTitle.length > 100) {
      setMessage("프로젝트 이름은 100자 이내로 입력해 주세요.");
      return;
    }
    if (!cleanContent) {
      setMessage("프로젝트 소개를 입력해 주세요.");
      return;
    }
    if (cleanContent.length > 5000) {
      setMessage("프로젝트 소개는 5000자 이내로 입력해 주세요.");
      return;
    }
    if (!editingId && !/^(?:[1-9][0-9]?|100)$/.test(capacity)) {
      setMessage("모집 인원은 1부터 100까지 숫자로 입력해 주세요.");
      return;
    }

    await run(async () => {
      if (editingId) {
        await api.update(editingId, {
          title: cleanTitle,
          content: cleanContent,
        });
        setSelectedId(editingId);
      } else {
        const post = await api.create({
          title: cleanTitle,
          content: cleanContent,
          capacity: Number(capacity),
        });
        setSelectedId(post.id);
      }
      resetForm();
      await refreshPosts();
    }, editingId ? "모집글을 수정했습니다." : "모집글을 등록했습니다.");
  }

  async function selectPost(postId) {
    setSelectedId(postId);
    setApplications([]);
    const post = posts.find((item) => item.id === postId);
    if (user && post && canEdit(post)) {
      await run(async () => {
        setApplications(await api.postApplications(postId));
      }, null);
    }
  }

  async function loadApplications(postId) {
    await run(async () => {
      setApplications(await api.postApplications(postId));
    }, "지원자 목록을 불러왔습니다.");
  }

  function handleLogout() {
    clearSession();
    setUser(null);
    setMyApplications([]);
    setApplications([]);
    setMessage("로그아웃했습니다.");
  }

  function startEdit(post) {
    setEditingId(post.id);
    setTitle(post.title);
    setContent(post.content);
    setCapacity(String(post.capacity));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function removePost(postId) {
    if (!window.confirm("모집글을 삭제할까요? 지원 내역도 함께 삭제됩니다.")) {
      return;
    }

    await run(async () => {
      await api.remove(postId);
      setSelectedId(null);
      setApplications([]);
      await refreshPosts();
      await refreshMyApplications();
    }, "모집글을 삭제했습니다.");
  }

  return (
    <main>
      <header className="hero">
        <div>
          <span className="eyebrow">GAME TEAM FINDER</span>
          <h1>같이 만들 게임 팀원 모집</h1>
          <p className="muted">
            아이디어를 올리고, 함께 만들 팀원을 찾아보세요.
          </p>
        </div>
      </header>

      <div role="status" className="message">{message}</div>

      <div className="layout">
        <aside className="sidebar">
          <section className="card">
            <div className="section-heading">
              <div>
                <span className="eyebrow">ACCOUNT</span>
                <h2>{user ? "내 계정" : registering ? "회원가입" : "로그인"}</h2>
              </div>
              {user && <span className="user-chip">접속 중</span>}
            </div>

            {user ? (
              <div className="account-info">
                <strong>{user.name}</strong>
                <span>{user.email}</span>
                <button className="button secondary full" onClick={handleLogout}>
                  로그아웃
                </button>
              </div>
            ) : (
              <form onSubmit={submitAuth} noValidate>
                {registering && (
                  <label>
                    이름
                    <input
                      value={name}
                      onChange={(event) => setName(event.target.value)}
                      maxLength={80}
                    />
                  </label>
                )}
                <label>
                  이메일
                  <input
                    type="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </label>
                <label>
                  비밀번호
                  <input
                    type="password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                  />
                </label>
                <button className="button primary full" disabled={busy}>
                  {registering ? "가입하고 로그인" : "로그인"}
                </button>
                <button
                  type="button"
                  className="text-button full"
                  onClick={() => setRegistering(!registering)}
                >
                  {registering ? "이미 계정이 있어요" : "새 계정 만들기"}
                </button>
                <p className="hint">
                  테스트 계정: alice@class.test 또는 bob@class.test<br />
                  비밀번호: Classroom!2026
                </p>
              </form>
            )}
          </section>

          <section className="card form-card">
            <div className="section-heading">
              <div>
                <span className="eyebrow">RECRUITMENT</span>
                <h2>{editingId ? "모집글 수정" : "모집글 등록"}</h2>
              </div>
            </div>

            <form onSubmit={submitPost} noValidate>
              <label>
                프로젝트 이름
                <input
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  maxLength={100}
                  placeholder="예: 2D 협동 로그라이크"
                />
              </label>

              <label>
                프로젝트 소개
                <textarea
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                  maxLength={5000}
                  placeholder="장르, 사용 엔진, 진행 단계와 원하는 역할을 적어주세요."
                />
              </label>

              {!editingId && (
                <label>
                  모집 인원
                  <input
                    type="text"
                    inputMode="numeric"
                    value={capacity}
                    onChange={(event) =>
                      setCapacity(event.target.value.replace(/[^0-9]/g, ""))
                    }
                  />
                </label>
              )}

              <div className="button-row">
                <button className="button primary" disabled={busy || !user}>
                  {editingId ? "수정 저장" : "모집글 등록"}
                </button>
                {editingId && (
                  <button
                    type="button"
                    className="button secondary"
                    onClick={resetForm}
                  >
                    취소
                  </button>
                )}
              </div>
              {!user && (
                <p className="hint">로그인 후 모집글을 등록할 수 있어요.</p>
              )}
            </form>
          </section>
        </aside>

        <section className="main-column">
          <section className="card list-card">
            <div className="section-heading list-heading">
              <div>
                <span className="eyebrow">OPEN CALLS</span>
                <h2>모집 중인 프로젝트</h2>
              </div>
              <button
                className="button secondary"
                onClick={() => run(refreshPosts, "모집글을 새로고침했습니다.")}
              >
                새로고침
              </button>
            </div>

            {posts.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon">＋</div>
                <strong>아직 모집글이 없어요</strong>
                <p>첫 프로젝트 모집글을 등록해 보세요.</p>
              </div>
            ) : (
              <div className="post-list">
                {posts.map((post) => (
                  <button
                    key={post.id}
                    className={`post-item ${selectedId === post.id ? "selected" : ""}`}
                    onClick={() => selectPost(post.id)}
                  >
                    <div className="post-item-top">
                      <span className={`status-pill ${post.status === "OPEN" ? "open" : "closed"}`}>
                        {statusNames[post.status] || post.status}
                      </span>
                      <span className="capacity-label">
                        {post.acceptedCount}/{post.capacity}명 승인
                      </span>
                    </div>
                    <strong>{post.title}</strong>
                    <span className="post-preview">{post.content}</span>
                    <span className="post-meta">
                      {post.authorName || "작성자"} ·{" "}
                      {new Date(post.createdAt).toLocaleDateString()}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </section>

          <section className="card detail-card">
            <div className="section-heading">
              <div>
                <span className="eyebrow">PROJECT DETAILS</span>
                <h2>모집글 상세</h2>
              </div>
              {selected && (
                <span className={`status-pill ${selected.status === "OPEN" ? "open" : "closed"}`}>
                  {statusNames[selected.status] || selected.status}
                </span>
              )}
            </div>

            {!selected ? (
              <div className="empty-state compact">
                <p>목록에서 프로젝트를 선택하면 상세 내용을 볼 수 있어요.</p>
              </div>
            ) : (
              <>
                <h3 className="detail-title">{selected.title}</h3>
                <div className="detail-facts">
                  <span>모집자 <strong>{selected.authorName}</strong></span>
                  <span>
                    모집 인원{" "}
                    <strong>
                      {selected.acceptedCount}/{selected.capacity}명 승인
                    </strong>
                  </span>
                </div>
                <p className="detail-content">{selected.content}</p>

                {user && canEdit(selected) ? (
                  <div className="owner-panel">
                    <div className="button-row">
                      <button
                        className="button secondary"
                        onClick={() => startEdit(selected)}
                      >
                        수정
                      </button>
                      <button
                        className="button danger-outline"
                        onClick={() => removePost(selected.id)}
                      >
                        삭제
                      </button>
                      {selected.status === "OPEN" && (
                        <button
                          className="button secondary"
                          disabled={busy}
                          onClick={() =>
                            run(async () => {
                              await api.closeRecruitment(selected.id);
                              await refreshPosts();
                              setApplications(
                                await api.postApplications(selected.id),
                              );
                            }, "모집을 마감했습니다.")
                          }
                        >
                          모집 마감
                        </button>
                      )}
                      <button
                        className="button secondary"
                        disabled={busy}
                        onClick={() => loadApplications(selected.id)}
                      >
                        지원자 새로고침
                      </button>
                    </div>

                    <div className="applicant-list">
                      <h3>지원자</h3>
                      {applications.length === 0 ? (
                        <p className="hint">아직 지원자가 없습니다.</p>
                      ) : (
                        applications.map((application) => (
                          <div className="applicant-row" key={application.id}>
                            <div>
                              <strong>{application.applicantName}</strong>
                              <span className={`status-text ${application.status.toLowerCase()}`}>
                                {statusNames[application.status] || application.status}
                              </span>
                            </div>

                            {application.status === "PENDING" &&
                              selected.status === "OPEN" && (
                                <div className="button-row small-buttons">
                                  <button
                                    className="button primary small"
                                    disabled={busy}
                                    onClick={() =>
                                      run(async () => {
                                        await api.decide(
                                          application.id,
                                          "ACCEPTED",
                                        );
                                        await refreshPosts();
                                        setApplications(
                                          await api.postApplications(selected.id),
                                        );
                                      }, "지원자를 승인했습니다.")
                                    }
                                  >
                                    승인
                                  </button>
                                  <button
                                    className="button secondary small"
                                    disabled={busy}
                                    onClick={() =>
                                      run(async () => {
                                        await api.decide(
                                          application.id,
                                          "REJECTED",
                                        );
                                        setApplications(
                                          await api.postApplications(selected.id),
                                        );
                                      }, "지원을 거절했습니다.")
                                    }
                                  >
                                    거절
                                  </button>
                                </div>
                              )}
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="applicant-panel">
                    {user ? (
                      myApplication ? (
                        <div className="application-state">
                          <span>내 지원 상태</span>
                          <strong className={`status-text ${myApplication.status.toLowerCase()}`}>
                            {statusNames[myApplication.status] || myApplication.status}
                          </strong>
                          {myApplication.status === "PENDING" && (
                            <button
                              className="button secondary"
                              disabled={busy}
                              onClick={() =>
                                run(async () => {
                                  await api.cancelApplication(myApplication.id);
                                  await refreshMyApplications();
                                }, "지원을 취소했습니다.")
                              }
                            >
                              지원 취소
                            </button>
                          )}
                        </div>
                      ) : selected.status === "OPEN" ? (
                        <button
                          className="button primary"
                          disabled={busy}
                          onClick={() =>
                            run(async () => {
                              await api.apply(selected.id);
                              await refreshMyApplications();
                            }, "지원했습니다. 모집자의 검토를 기다려 주세요.")
                          }
                        >
                          이 프로젝트에 지원
                        </button>
                      ) : (
                        <p className="hint">마감된 모집글에는 지원할 수 없습니다.</p>
                      )
                    ) : (
                      <p className="hint">
                        로그인하면 모집 중인 프로젝트에 지원할 수 있어요.
                      </p>
                    )}
                  </div>
                )}
              </>
            )}
          </section>

          {user && (
            <section className="card my-applications-card">
              <div className="section-heading">
                <div>
                  <span className="eyebrow">MY ACTIVITY</span>
                  <h2>내 지원 내역</h2>
                </div>
                <button
                  className="button secondary"
                  onClick={() =>
                    run(refreshMyApplications, "지원 내역을 새로고침했습니다.")
                  }
                >
                  새로고침
                </button>
              </div>

              {myApplications.length === 0 ? (
                <p className="hint">지원한 프로젝트가 없습니다.</p>
              ) : (
                myApplications.map((application) => {
                  const post = posts.find(
                    (item) => item.id === application.postId,
                  );
                  return (
                    <button
                      className="my-application-row"
                      key={application.id}
                      onClick={() => setSelectedId(application.postId)}
                    >
                      <span>
                        {post?.title || `모집글 #${application.postId}`}
                      </span>
                      <span className={`status-text ${application.status.toLowerCase()}`}>
                        {statusNames[application.status] || application.status}
                      </span>
                    </button>
                  );
                })
              )}
            </section>
          )}
        </section>
      </div>

      <footer>
        게임 팀원 모집 서비스 · 프로젝트 참여 신청은 모집자 승인 후 확정됩니다.
      </footer>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
