const addressPartLabels = {
  street: "Đường",
  extra: "Chi tiết",
  ward: "Phường/xã",
  province: "Tỉnh/TP",
};
const addressPartRequiredMessages = {
  street: "Nhập số nhà, tên đường hoặc thôn/ấp.",
  ward: "Nhập phường hoặc xã.",
  province: "Nhập tỉnh hoặc thành phố.",
};
const addressSeparator = " · ";

function normalizeAddressText(value) {
  return value?.trim().replace(/\s+/g, " ") || "";
}

function formatAddressParts(parts) {
  return Object.keys(addressPartLabels).map((key) => parts[key]).filter(Boolean).join(", ");
}

function serializeProfileAddress(parts) {
  // The profile API stores a single text field. Labels keep it readable and reversible.
  return Object.entries(addressPartLabels)
    .filter(([key]) => parts[key])
    .map(([key, label]) => `${label}: ${parts[key].replace(/(^| )(·+)(?= |$)/g, "$1·$2")}`)
    .join(addressSeparator);
}

function parseProfileAddress(value) {
  const address = normalizeAddressText(value);
  if (!address) return null;

  const sections = address.split(addressSeparator);
  const parts = {};
  for (const [key, label] of Object.entries(addressPartLabels)) {
    const prefix = `${label}: `;
    if (sections[0]?.startsWith(prefix)) {
      parts[key] = sections.shift().slice(prefix.length).replace(/(^| )·(·+)(?= |$)/g, "$1$2");
    }
  }
  if (Object.keys(addressPartRequiredMessages).some((key) => !parts[key])) return null;
  return serializeProfileAddress(parts) === address ? parts : null;
}

function formatProfileAddress(value) {
  const parts = parseProfileAddress(value);
  return parts ? formatAddressParts(parts) : normalizeAddressText(value);
}
