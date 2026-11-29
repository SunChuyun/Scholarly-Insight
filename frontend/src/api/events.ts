export function refreshInteractions() {
  window.dispatchEvent(new Event("paper-interactions-changed"));
}
