(() => {
  const transactionCode = new URLSearchParams(window.location.search).get("transaction_code");
  const message = document.getElementById("sandbox-message");
  const successButton = document.getElementById("pay-success");
  const failedButton = document.getElementById("pay-failed");
  const statusLabel = document.getElementById("payment-status");
  const methodLabels = {
    COD: "Thanh toán khi nhận hàng",
    VNPAY_SANDBOX: "VNPAY Sandbox",
    MOMO_SANDBOX: "MoMo Sandbox",
  };
  let busy = false;
  let currentStatus = null;

  function showMessage(text, state) {
    message.textContent = text;
    message.dataset.state = state || "";
  }

  function setBusy(value) {
    busy = value;
    const pending = currentStatus === null || currentStatus === "PENDING";
    successButton.disabled = value || (!pending && currentStatus !== "SUCCESS");
    failedButton.disabled = value || (!pending && currentStatus !== "FAILED");
  }

  function setPaymentState(payment) {
    currentStatus = payment.status;
    document.getElementById("transaction-code").textContent = payment.transaction_code;
    document.getElementById("order-id").textContent = String(payment.order_id);
    document.getElementById("payment-amount").textContent = new Intl.NumberFormat("vi-VN", {
      style: "currency",
      currency: "VND",
    }).format(Number(payment.amount));
    document.getElementById("payment-method").textContent =
      methodLabels[payment.payment_method] || payment.payment_method;
    statusLabel.textContent = payment.status;

    const pending = payment.status === "PENDING";
    successButton.disabled = !pending && payment.status !== "SUCCESS";
    failedButton.disabled = !pending && payment.status !== "FAILED";
    successButton.textContent = payment.status === "SUCCESS"
      ? "Gửi lại kết quả thành công"
      : "Mô phỏng thành công";
    failedButton.textContent = payment.status === "FAILED"
      ? "Gửi lại kết quả thất bại"
      : "Mô phỏng thất bại";
    setBusy(busy);
  }

  async function loadPayment() {
    if (!transactionCode) {
      showMessage("Thiếu mã giao dịch trong đường dẫn.", "error");
      return;
    }

    try {
      const response = await fetch(
        `/api/v1/payments/sandbox/${encodeURIComponent(transactionCode)}`,
      );
      const body = await response.json();
      if (!response.ok || body.success !== true || !body.data) {
        throw new Error(body.detail || body.message || "Không thể tải giao dịch.");
      }

      setPaymentState(body.data);
      if (body.data.status === "PENDING") {
        showMessage("Chọn một kết quả để tiếp tục.", "");
      } else {
        showMessage(
          "Giao dịch đã có kết quả. Có thể gửi lại cùng kết quả nếu lần thông báo trước gặp lỗi.",
          "",
        );
      }
    } catch (error) {
      showMessage(error.message || "Không thể tải giao dịch.", "error");
    }
  }

  async function submitResult(result) {
    if (busy || !transactionCode) return;
    setBusy(true);
    showMessage("Đang cập nhật giao dịch và thông báo cho Order Service...", "");
    try {
      const response = await fetch(
        `/api/v1/payments/sandbox/${encodeURIComponent(transactionCode)}/result`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status: result }),
        },
      );
      const body = await response.json();
      if (!response.ok || body.success !== true || !body.data) {
        throw new Error(body.detail || body.message || "Không thể xử lý kết quả thanh toán.");
      }

      setPaymentState(body.data);
      showMessage(
        result === "SUCCESS"
          ? "Thanh toán giả lập thành công; đơn đã được xác nhận và tồn kho đã trừ."
          : "Thanh toán giả lập thất bại; đơn đã được đánh dấu thất bại và tồn kho được hoàn.",
        "success",
      );
    } catch (error) {
      showMessage(
        `${error.message || "Không thể xử lý kết quả."} Có thể bấm lại cùng kết quả để thử gửi webhook lần nữa.`,
        "error",
      );
    } finally {
      setBusy(false);
    }
  }

  successButton.addEventListener("click", () => submitResult("SUCCESS"));
  failedButton.addEventListener("click", () => submitResult("FAILED"));
  loadPayment();
})();
