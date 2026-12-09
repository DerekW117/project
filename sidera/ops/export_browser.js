// Run in the developer console on the original Sidera Site.
(() => {
  const data = Object.fromEntries(
    ["watch", "notes", "templates", "history"].map(key =>
      [key, JSON.parse(localStorage.getItem("gs-" + key) ?? "[]")])
  );
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"}));
  const a = document.createElement("a");
  a.href = url;
  a.download = "browser.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
})();
