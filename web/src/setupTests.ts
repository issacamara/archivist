import "@testing-library/jest-dom/vitest";

// jsdom has no modal <dialog>; emulate showModal/close (Escape is tested by firing "cancel").
const proto = HTMLDialogElement.prototype;
if (!proto.showModal) {
  proto.showModal = function () {
    this.setAttribute("open", "");
  };
  proto.close = function () {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
}
