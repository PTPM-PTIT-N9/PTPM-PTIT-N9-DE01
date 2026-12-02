import {
  byId, formatPrice, formatQuantity, labeledCell, request, showMessage, startAdmin, tableRow,
} from "./admin.js";

const compact = new Intl.NumberFormat("vi-VN", { notation: "compact", maximumFractionDigits: 1 });
let revenueChart;

function periodLabel(period) {
  return period.split("-").reverse().join("/");
}

function renderChart(buckets) {
  const box = byId("revenue-chart-box");
  const dataTable = byId("revenue-data");
  const feedback = byId("chart-message");
  revenueChart?.destroy();
  revenueChart = undefined;
  byId("revenue-rows").replaceChildren(...buckets.map((item) => tableRow(periodLabel(item.period), formatPrice(item.revenue))));
  dataTable.hidden = buckets.length === 0;
  box.hidden = buckets.length === 0 || !window.Chart;
  if (!buckets.length) {
    showMessage(feedback, "Chưa có doanh thu trong kỳ đã chọn.");
    return;
  }
  if (!window.Chart) {
    showMessage(feedback, "Không tải được biểu đồ. Số liệu có trong bảng bên dưới.", "error");
    dataTable.open = true;
    return;
  }

  showMessage(feedback);
  revenueChart = new window.Chart(byId("revenue-chart"), {
    type: "bar",
    data: {
      labels: buckets.map((item) => periodLabel(item.period)),
      datasets: [{
        label: "Doanh thu",
        data: buckets.map((item) => Number(item.revenue)),
        backgroundColor: "#367dcc",
        hoverBackgroundColor: "#1854a3",
        borderRadius: 5,
        maxBarThickness: 52,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      locale: "vi-VN",
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: ({ raw }) => formatPrice(raw) } },
      },
      scales: {
        x: { grid: { display: false }, ticks: { maxRotation: 0, maxTicksLimit: 10 } },
        y: { beginAtZero: true, ticks: { callback: (value) => compact.format(value) + " ₫" } },
      },
    },
  });
}

function setup() {
  const filter = byId("report-filter");
  const submit = filter.querySelector('button[type="submit"]');
  const report = byId("report-results");
  const feedback = byId("report-message");

  async function load() {
    if (submit.disabled) return;
    const { period, start_date, end_date } = filter.elements;
    if (start_date.value && end_date.value && start_date.value > end_date.value) {
      showMessage(feedback, "Từ ngày phải trước hoặc trùng với Đến ngày.", "error");
      return;
    }

    const query = new URLSearchParams({ period: period.value });
    if (start_date.value) query.set("start_date", start_date.value);
    if (end_date.value) query.set("end_date", end_date.value);

    submit.disabled = true;
    showMessage(feedback, "Đang tải báo cáo…");
    try {
      const data = await request("orders/admin/analytics?" + query);
      byId("revenue-total").textContent = formatPrice(data.total_revenue);
      byId("order-total").textContent = formatQuantity(data.total_orders);
      byId("top-rows").replaceChildren(...data.top_products.map((product) => tableRow(
        labeledCell(product.product_name, "#" + product.product_id),
        formatQuantity(product.sold_quantity),
        formatPrice(product.revenue),
      )));
      showMessage(byId("top-message"), data.top_products.length ? "" : "Chưa có sản phẩm bán chạy trong kỳ đã chọn.");
      report.hidden = false;
      renderChart(data.revenue_by_period);
      showMessage(feedback);
    } catch (error) {
      report.hidden = true;
      showMessage(feedback, error.message, "error");
    } finally {
      submit.disabled = false;
    }
  }

  filter.addEventListener("submit", (event) => {
    event.preventDefault();
    void load();
  });
  return load();
}

void startAdmin(setup);
