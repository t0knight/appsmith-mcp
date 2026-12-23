(async () => {
    const saveJsBody = __SAVE_JS_BODY__;
    const out = [];
    for (const u of UPDATES) {
        const id = u.js_object_id;
        const col = (window.__store.getState().entities.jsActions || []).find(j => j.config?.id === id);
        if (!col) { out.push({ id, error: `js object ${id} not found` }); continue; }
        const r = { id, name: col.config.name };
        out.push(r);
        if (typeof u.body !== "string" || !u.body.trim()) { r.error = "`body` is missing or empty; nothing was written"; continue; }
        Object.assign(r, await saveJsBody(id, u.body));
    }
    return out;
})()
