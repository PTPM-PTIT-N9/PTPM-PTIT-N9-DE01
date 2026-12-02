(() => {
  const navigation = document.querySelector("[data-account-nav]");
  if (navigation) {
    const showAccountLinks = () => {
      const signedIn = Boolean(getAccessToken());
      navigation.querySelectorAll("[data-guest]").forEach((link) => { link.hidden = signedIn; });
      navigation.querySelector("[data-signed-in]").hidden = !signedIn;
    };
    showAccountLinks();
    window.addEventListener("pageshow", showAccountLinks);
    window.addEventListener("storage", showAccountLinks);
  }

  const form = document.querySelector("[data-account-form]");
  if (!form) return;

  const page = form.dataset.accountForm;
  const params = new URLSearchParams(window.location.search);
  const next = getShoppingPath(params.get("next"));
  const nextPath = next ? new URL(next, window.location.origin).pathname : null;
  const nextAdmin = nextPath && adminPath.test(nextPath) ? next : null;
  const requiredRole = {
    "/admin/categories.html": "MANAGER",
    "/admin/products.html": "MANAGER",
    "/admin/inventory.html": "ADMIN",
    "/admin/orders.html": "ADMIN",
    "/admin/vouchers.html": "ADMIN",
  }[nextPath];
  const requiredRoleName = { ADMIN: "Admin", MANAGER: "Manager" }[requiredRole];
  if (next && (page === "login" || page === "register")) {
    for (const link of document.querySelectorAll('a[href="/login.html"], a[href="/register.html"]')) {
      link.href = `${link.pathname}?${new URLSearchParams({ next })}`;
    }
  }
  const fields = form.elements;
  const editableFields = [...form.querySelectorAll("input:not([readonly]), textarea")];
  const addressInputs = [...form.querySelectorAll("[data-address-part]")];
  const fieldset = form.querySelector("fieldset");
  const alert = document.getElementById("account-message");
  const retry = document.getElementById("profile-retry");
  const profileUrl = "/api/v1/users/profile";
  const validPhone = /^0[0-9]{9}$/;
  const requiredMessages = {
    full_name: "Vui lòng nhập họ và tên.",
    email: "Vui lòng nhập email.",
    phone: "Vui lòng nhập số điện thoại.",
    password: "Vui lòng nhập mật khẩu.",
    password_confirmation: "Vui lòng nhập lại mật khẩu.",
  };
  let savedProfile;
  let savedAddressParts;
  let removeAddress = false;

  function showMessage(message, state = "danger") {
    alert.className = message ? `alert alert-${state}` : "";
    alert.textContent = message;
  }

  function renderProfile(profile) {
    savedProfile = profile;
    fields.namedItem("full_name").value = profile.full_name;
    fields.namedItem("email").value = profile.email;
    fields.namedItem("phone").value = profile.phone ?? "";
    const managementLink = document.getElementById("profile-admin-link");
    managementLink.hidden = !["ADMIN", "MANAGER"].includes(profile.role);
    managementLink.href = profile.role === "MANAGER" ? "/admin/products.html" : "/admin/";
    savedAddressParts = parseProfileAddress(profile.address);
    removeAddress = false;
    for (const input of addressInputs) input.value = savedAddressParts?.[input.dataset.addressPart] ?? "";
    document.getElementById("legacy-profile-address-text").textContent = profile.address ?? "";
    updateAddressState();
  }

  function hasAddressDraft() {
    return addressInputs.some((input) => fieldValue(input));
  }

  function updateAddressState() {
    const hasSavedAddress = Boolean(savedProfile?.address);
    document.getElementById("legacy-profile-address").hidden = !hasSavedAddress || Boolean(savedAddressParts) || removeAddress;
    document.getElementById("clear-profile-address").hidden = !hasSavedAddress || removeAddress;
    document.getElementById("profile-address-removal").hidden = !removeAddress || hasAddressDraft();
  }

  function profileAddressUpdate() {
    if (hasAddressDraft()) {
      const parts = Object.fromEntries(addressInputs.map((input) => [input.dataset.addressPart, fieldValue(input)]));
      return serializeProfileAddress(parts);
    }
    if (removeAddress || savedAddressParts) return null;
    return savedProfile.address ?? null;
  }

  function requireSession() {
    if (getAccessToken()) return true;
    window.location.replace("/login.html?reason=required");
    return false;
  }

  async function loadProfile() {
    if (!requireSession()) return;
    retry.hidden = true;
    showMessage("Đang tải hồ sơ…", "info");
    try {
      const { data } = await apiFetch(profileUrl, { cache: "no-store" });
      renderProfile(data);
      fieldset.disabled = false;
      showMessage("");
    } catch (error) {
      if (error instanceof TypeError || error instanceof ReferenceError) {
        console.error(error);
        showMessage("Không thể hiển thị hồ sơ. Vui lòng tải lại trang.");
      } else {
        showMessage(error.message);
      }
      retry.hidden = false;
    }
  }

  function fieldValue(field) {
    if (field.dataset.addressPart) return normalizeAddressText(field.value);
    if (field.name === "full_name") return field.value.trim().replace(/\s+/g, " ");
    if (field.name === "email" || field.name === "phone") return field.value.trim();
    return field.value;
  }

  function validationMessage(field) {
    const value = fieldValue(field);
    const addressPart = field.dataset.addressPart;
    if (addressPart && !value && hasAddressDraft()) return addressPartRequiredMessages[addressPart] || "";
    if (field.required && !value) return requiredMessages[field.name];
    if (field.maxLength >= 0 && value.length > field.maxLength) {
      return `Vui lòng nhập tối đa ${field.maxLength} ký tự.`;
    }

    switch (field.name) {
      case "full_name":
        return value.length < 2 ? "Họ tên phải có ít nhất 2 ký tự." : "";
      case "email":
        return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value) ? "" : "Vui lòng nhập địa chỉ email hợp lệ.";
      case "password":
        if (new TextEncoder().encode(value).length > 72) return "Mật khẩu không được vượt quá 72 byte.";
        return page === "register" && [...value].length < 8 ? "Mật khẩu phải có ít nhất 8 ký tự." : "";
      case "password_confirmation":
        return value === fields.namedItem("password").value ? "" : "Mật khẩu nhập lại không khớp.";
      case "phone": {
        const changed = page !== "profile" || value !== (savedProfile.phone?.trim() || "");
        return changed && value && !validPhone.test(value) ? "Số điện thoại phải có 10 chữ số và bắt đầu bằng 0." : "";
      }
      default:
        return "";
    }
  }

  function showFieldError(field, message) {
    const feedback = document.getElementById(`${field.id}-error`);
    field.setCustomValidity(message);
    field.classList.toggle("is-invalid", Boolean(message));
    if (message) {
      field.setAttribute("aria-invalid", "true");
    } else {
      field.removeAttribute("aria-invalid");
    }
    if (feedback.textContent !== message) feedback.textContent = message;
  }

  function normalizeAndValidate() {
    let firstInvalid;
    for (const field of editableFields) {
      const value = fieldValue(field);
      if (field.value !== value) field.value = value;
      const message = validationMessage(field);
      showFieldError(field, message);
      if (message) firstInvalid ??= field;
    }
    firstInvalid?.focus();
    return !firstInvalid;
  }

  function showSubmissionError(error) {
    const messages = new Map(error.fieldErrors);
    if (page === "register" && error.code === "EMAIL_ALREADY_EXISTS") messages.set("email", error.message);
    if (page === "login" && error.code === "INVALID_CREDENTIALS") messages.set("password", error.message);

    let firstInvalid;
    for (const field of editableFields) {
      const message = messages.get(field.name);
      if (!message) continue;
      showFieldError(field, message);
      firstInvalid ??= field;
    }
    if (!firstInvalid) showMessage(error.message);
    return firstInvalid;
  }

  form.addEventListener("input", (event) => {
    const field = event.target;
    if (field.classList.contains("is-invalid")) showFieldError(field, validationMessage(field));

    if (field.dataset.addressPart) {
      for (const input of addressInputs) {
        if (input.classList.contains("is-invalid")) showFieldError(input, validationMessage(input));
      }
      updateAddressState();
    }

    const relatedField = field.name === "password" ? fields.namedItem("password_confirmation")
      : page === "login" && field.name === "email" ? fields.namedItem("password")
        : null;
    if (relatedField?.classList.contains("is-invalid")) {
      showFieldError(relatedField, validationMessage(relatedField));
    }
  });

  for (const toggle of form.querySelectorAll(".password-toggle")) {
    const password = document.getElementById(toggle.getAttribute("aria-controls"));
    toggle.addEventListener("click", () => {
      const show = password.type === "password";
      password.type = show ? "text" : "password";
      toggle.setAttribute("aria-pressed", String(show));
    });
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (fieldset.disabled || (page === "profile" && !requireSession())) return;
    showMessage("");
    if (!normalizeAndValidate()) return;

    const payload = Object.fromEntries(new FormData(form));
    fieldset.disabled = true;
    let invalidField;
    try {
      if (page === "register") {
        delete payload.password_confirmation;
        await apiFetch("/api/v1/auth/register", { method: "POST", auth: false, json: payload });
        const registration = new URLSearchParams({ registered: "1" });
        if (next) registration.set("next", next);
        window.location.replace(`/login.html?${registration}`);
      } else if (page === "login") {
        const { data } = await apiFetch("/api/v1/auth/login", { method: "POST", auth: false, json: payload });
        const token = data?.access_token;
        if (typeof token !== "string" || !token) {
          throw new Error("Máy chủ không trả về mã đăng nhập. Vui lòng thử lại.");
        }
        const { data: identity } = await apiFetch("/api/v1/auth/me", {
          auth: false, headers: { Authorization: `Bearer ${token}` }, cache: "no-store",
        });
        if (requiredRole && identity.role !== requiredRole) {
          throw new Error(`Trang này cần tài khoản ${requiredRoleName}. Vui lòng đăng nhập bằng tài khoản phù hợp.`);
        }
        const destination = identity.role === "ADMIN" ? nextAdmin ?? "/admin/" : next ?? "/profile.html";
        localStorage.setItem(ACCESS_TOKEN_KEY, token);
        window.location.replace(destination);
      } else {
        const phone = payload.phone || null;
        const address = profileAddressUpdate();
        const updates = {};
        if (phone !== (savedProfile.phone?.trim() || null)) updates.phone = phone;
        if (address !== (savedProfile.address ?? null)) updates.address = address;
        if (Object.keys(updates).length === 0) {
          showMessage("Bạn chưa thay đổi thông tin hồ sơ.", "info");
          return;
        }
        const { data, message } = await apiFetch(profileUrl, { method: "PUT", json: updates });
        renderProfile(data);
        showMessage(message, "success");
      }
    } catch (error) {
      invalidField = showSubmissionError(error);
    } finally {
      fieldset.disabled = false;
    }
    invalidField?.focus();
  });

  if (page === "login") {
    if (params.has("registered")) {
      showMessage("Đăng ký thành công. Bạn có thể đăng nhập ngay.", "success");
    } else if (params.get("reason") === "expired") {
      showMessage("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "info");
    } else if (params.get("reason") === "required") {
      let prompt = next ? "Vui lòng đăng nhập để tiếp tục mua sắm." : "Vui lòng đăng nhập để xem hồ sơ.";
      if (requiredRoleName) prompt = `Đăng nhập bằng tài khoản ${requiredRoleName} để mở trang này.`;
      else if (nextAdmin) prompt = "Vui lòng đăng nhập để truy cập trang quản trị.";
      showMessage(prompt, "info");
    }
  }

  if (page === "profile") {
    document.getElementById("clear-profile-address").addEventListener("click", () => {
      removeAddress = true;
      for (const input of addressInputs) {
        input.value = "";
        showFieldError(input, "");
      }
      updateAddressState();
      addressInputs[0].focus();
    });
    document.getElementById("account-logout").addEventListener("click", () => {
      clearAccessToken();
      window.location.replace("/login.html");
    });
    retry.addEventListener("click", loadProfile);
    window.addEventListener("pageshow", (event) => {
      if (event.persisted && requireSession()) window.location.reload();
    });
    window.addEventListener("storage", (event) => {
      if ((event.key === ACCESS_TOKEN_KEY || event.key === null) && requireSession()) window.location.reload();
    });
    loadProfile();
  }
})();
