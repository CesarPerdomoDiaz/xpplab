// Installed before Material's search worker receives its setup message.
// Incoming locations are site-relative, including on versioned deployments.
self.addEventListener("message", function scope(event) {
    const setup = event.data?.data;
    if (!Array.isArray(setup?.docs)) return;
    const spanish = "__XPPLAB_LOCALE__" === "es";
    setup.docs = setup.docs.filter(doc => /^\/?learn\/es\//.test(doc.location) === spanish);
    self.removeEventListener("message", scope);
});
