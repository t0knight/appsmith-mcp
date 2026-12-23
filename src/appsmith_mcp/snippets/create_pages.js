(async () => {
    const store = window.__store;
    const applicationId = store.getState().ui.applications?.currentApplication?.id;
    if (!applicationId) return { error: "no current application — open an app editor first" };
    const pages = () => store.getState().entities.pageList?.pages || [];
    const out = [];
    for (const name of NAMES) {
        // One at a time: the editor drops a create dispatched while another one is running.
        const before = new Set(pages().map(p => p.pageId));
        const created = () => pages().find(p => !before.has(p.pageId) && p.pageName === name);
        store.dispatch({
            type: "CREATE_PAGE_INIT",
            payload: {
                applicationId, name,
                layouts: [{ dsl: { widgetName: "MainContainer", type: "CANVAS_WIDGET", widgetId: "0", children: [], leftColumn: 0, rightColumn: 0, topRow: 0, bottomRow: 0, version: 94 } }],
            },
        });
        for (const end = Date.now() + WAIT_MS; Date.now() < end && !created();) await new Promise(r => setTimeout(r, 100));
        const pageId = created()?.pageId || null;
        out.push({ name, applicationId, pageId, ...(pageId ? {} : { error: "the page did not appear: the name may be taken or invalid" }) });
    }
    return out;
})()
