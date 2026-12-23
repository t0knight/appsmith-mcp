(async () => {
    const nameOf = id => (window.__store.getState().entities.canvasWidgets || {})[id]?.widgetName;
    const out = [];
    for (const u of UPDATES) {
        const r = { widgetId: u.widget_id, requestedName: u.new_name };
        out.push(r);
        if (nameOf(u.widget_id) === undefined) { r.error = "not found"; continue; }
        if (nameOf(u.widget_id) !== u.new_name) {
            // One at a time: the rename saga is takeLatest, so a second dispatch cancels the first.
            window.__store.dispatch({
                type: "UPDATE_WIDGET_NAME_INIT",
                payload: { id: u.widget_id, newName: u.new_name },
            });
            for (const end = Date.now() + WAIT_MS; Date.now() < end && nameOf(u.widget_id) !== u.new_name;) {
                await new Promise(res => setTimeout(res, 50));
            }
        }
        r.appliedName = nameOf(u.widget_id) ?? null;
        if (r.appliedName !== u.new_name) r.error = "rename not applied: the name may be taken or invalid";
    }
    return out;
})()
