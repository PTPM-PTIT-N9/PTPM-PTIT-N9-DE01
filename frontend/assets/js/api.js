const ACCESS_TOKEN_KEY = "soa_store_access_token";
const adminPath = /^\/admin(?:\/|\/(?:index|categories|products|inventory|orders|vouchers)\.html)?$/;

function getAccessToken() {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

function clearAccessToken() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
}

function getShoppingPath(path) {
  if (!path) return null;
  try {
    const url = new URL(path, window.location.origin);
    const shopping = ["/cart.html", "/checkout.html", "/orders.html", "/product-detail.html"].includes(url.pathname);
    if (url.origin === window.location.origin && (shopping || adminPath.test(url.pathname))) {
      return `${url.pathname}${url.search}${url.hash}`;
    }
  } catch {
    // Invalid return paths use the regular account flow.
  }
  return null;
}

function loginUrl(reason) {
  const params = new URLSearchParams({ reason });
  const next = getShoppingPath(window.location.href);
  if (next) params.set("next", next);
  return `/login.html?${params}`;
}

async function apiFetch(path, { auth = true, json, headers, ...options } = {}) {
  const url = new URL(path, window.location.origin);
  if (url.origin !== window.location.origin || !url.pathname.startsWith("/api/v1/")) {
    throw new Error("Đường dẫn API không hợp lệ.");
  }

  const requestHeaders = new Headers(headers);
  requestHeaders.set("Accept", "application/json");
  const token = auth ? getAccessToken() : null;
  if (token) {
    requestHeaders.set("Authorization", `Bearer ${token}`);
  }
  if (json !== undefined) {
    requestHeaders.set("Content-Type", "application/json");
    options.body = JSON.stringify(json);
  }

  let response;
  try {
    response = await fetch(url, { ...options, headers: requestHeaders });
  } catch {
    throw new Error("Không thể kết nối máy chủ. Vui lòng thử lại.");
  }

  if (response.status === 401 && token && getAccessToken() === token) {
    clearAccessToken();
    window.location.replace(loginUrl("expired"));
    throw new Error("Phiên đăng nhập đã hết hạn.");
  }

  const body = await response.json().catch(() => null);
  if (response.ok && body?.success === true) {
    return body;
  }
  const detail = body?.detail;
  const issues = Array.isArray(detail) ? detail : [];
  const detailMessage = typeof detail === "string" ? detail : issues.map((issue) => issue?.msg).filter(Boolean).join(". ");
  const message = response.status === 429 ? "Bạn thao tác quá nhanh. Vui lòng đợi một lát rồi thử lại."
    : body?.message || detailMessage || "Máy chủ không thể xử lý yêu cầu. Vui lòng thử lại.";
  const error = new Error(message);
  error.status = response.status;
  error.code = body?.code;
  error.fieldErrors = issues
    .filter((issue) => issue?.loc?.[0] === "body" && issue.loc.length === 2 && typeof issue.msg === "string")
    .map((issue) => [issue.loc[1], issue.msg]);
  throw error;
}
