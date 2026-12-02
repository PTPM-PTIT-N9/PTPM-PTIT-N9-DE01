import {
  actionGroup, badge, byId, createEditor, createListing, deleteButton, formatPrice, formatQuantity,
  labeledCell, makeButton, pageSize, recordPath, request, startAdmin, tableRow,
} from "./admin.js";

const vietnamOffset = 7 * 60 * 60 * 1000;
const vietnamDateFormat = new Intl.DateTimeFormat("vi-VN", {
  dateStyle: "short", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh",
});
const percentFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const voucherDate = (timestamp) => new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(timestamp) ? timestamp : timestamp + "Z");

function setup() {
  const load = createListing({
    fetchPage: async (page) => {
      const query = new URLSearchParams({ skip: (page - 1) * pageSize, limit: pageSize + 1 });
      const items = await request("vouchers?" + query);
      return { items: items.slice(0, pageSize), hasNext: items.length > pageSize };
    },
    renderItem: (voucher) => {
      const expiry = voucherDate(voucher.expired_at);
      const status = expiry <= new Date() ? badge("Hết hạn", "red")
        : voucher.used_count >= voucher.usage_limit ? badge("Hết lượt", "amber") : badge("Còn hiệu lực", "green");
      const code = labeledCell(voucher.code);
      code.append(status);
      return tableRow(
        code,
        voucher.discount_type === "PERCENT" ? percentFormat.format(Number(voucher.discount_value)) + "%" : formatPrice(voucher.discount_value),
        formatPrice(voucher.min_order_value),
        formatQuantity(voucher.used_count) + " / " + formatQuantity(voucher.usage_limit),
        vietnamDateFormat.format(expiry),
        actionGroup(
          makeButton("Sửa", () => openEditor("Sửa voucher", voucher)),
          deleteButton({
            title: "Xóa voucher", description: "Xóa voucher " + voucher.code + "?",
            resource: recordPath("vouchers", voucher.id), success: "Đã xóa voucher.", reload: load,
          }),
        ),
      );
    },
    empty: "Chưa có voucher.",
  });

  const updateDiscountLimit = (fields) => {
    fields.discount_value.max = fields.discount_type.value === "PERCENT" ? "100" : "9999999999999.99";
  };
  const form = byId("editor-form");
  form.elements.discount_type.addEventListener("change", () => updateDiscountLimit(form.elements));
  const openEditor = createEditor({
    fill: (voucher, fields) => {
      fields.usage_limit.min = Math.max(1, voucher?.used_count ?? 0);
      if (voucher) {
        for (const key of ["code", "discount_type", "discount_value", "min_order_value", "usage_limit"]) {
          fields[key].value = voucher[key];
        }
        fields.expired_at.value = new Date(voucherDate(voucher.expired_at).getTime() + vietnamOffset).toISOString().slice(0, 19);
      } else {
        fields.min_order_value.value = "0";
        fields.usage_limit.value = "1";
      }
      updateDiscountLimit(fields);
    },
    save: (voucher, fields) => {
      const code = fields.code.value.trim();
      const expiry = new Date(fields.expired_at.value + "+07:00");
      if (!code) throw new Error("Nhập mã voucher.");
      if (Number.isNaN(expiry.getTime()) || expiry <= new Date()) throw new Error("Chọn thời hạn trong tương lai.");
      return request(recordPath("vouchers", voucher?.id), {
        method: voucher ? "PUT" : "POST",
        json: {
          code,
          discount_type: fields.discount_type.value,
          discount_value: fields.discount_value.value,
          min_order_value: fields.min_order_value.value,
          usage_limit: fields.usage_limit.valueAsNumber,
          expired_at: expiry.toISOString(),
        },
      });
    },
    savedMessage: "Đã lưu voucher.", reload: load,
  });

  byId("add-record").addEventListener("click", () => openEditor("Thêm voucher"));
  return load();
}

void startAdmin(setup);
