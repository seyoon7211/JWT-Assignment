let session = { accessToken: "", user: null };

export const getSession = () => session;

export function clearSession() {
  session = { accessToken: "", user: null };
}

function authorizationHeaders() {
  return session.accessToken
    ? { Authorization: `Bearer ${session.accessToken}` }
    : {};
}

export async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...authorizationHeaders(),
      ...options.headers,
    },
  });

  let data = null;
  if (response.status !== 204) {
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { message: text };
      }
    }
  }

  if (!response.ok) {
    if (response.status === 401) {
      clearSession();
    }
    const error = new Error(
      data?.message || data?.code || `HTTP ${response.status}`,
    );
    error.status = response.status;
    error.code = data?.code;
    throw error;
  }

  return data;
}

export async function login(email, password) {
  const data = await request("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  session = { accessToken: data.accessToken, user: data.user };
  return session.user;
}

export async function register(name, email, password) {
  return request("/auth/register", {
    method: "POST",
    body: JSON.stringify({ name, email, password }),
  });
}

export function canEdit(post) {
  return Boolean(session.user && post && session.user.id === post.authorId);
}

export const api = {
  list: () => request("/posts"),
  detail: (id) => request(`/posts/${id}`),
  create: (input) =>
    request("/posts", { method: "POST", body: JSON.stringify(input) }),
  update: (id, input) =>
    request(`/posts/${id}`, { method: "PUT", body: JSON.stringify(input) }),
  remove: (id) => request(`/posts/${id}`, { method: "DELETE" }),
  me: () => request("/me"),
  apply: (postId) =>
    request(`/posts/${postId}/applications`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  myApplications: () => request("/applications/mine"),
  postApplications: (postId) => request(`/posts/${postId}/applications`),
  decide: (applicationId, decision) =>
    request(`/applications/${applicationId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    }),
  cancelApplication: (applicationId) =>
    request(`/applications/${applicationId}/cancel`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  closeRecruitment: (postId) =>
    request(`/posts/${postId}/close`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
};
