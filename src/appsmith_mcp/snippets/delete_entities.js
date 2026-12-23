(async () => {
    // Delete queries, JS objects, pages or datasources through the editor's own action.
    const entities = () => window.__store.getState().entities;
    const configs = list => (list || []).map(x => x.config).filter(Boolean);
    const { type, label, all, id: idOf = x => x.id, name = x => x.name } = {
        query: { type: "DELETE_ACTION_INIT", label: "query", all: () => configs(entities().actions) },
        js_object: { type: "DELETE_JS_ACTION_INIT", label: "js object", all: () => configs(entities().jsActions) },
        page: { type: "DELETE_PAGE_INIT", label: "page", all: () => entities().pageList?.pages || [], id: p => p.pageId, name: p => p.pageName },
        datasource: { type: "DELETE_DATASOURCE_INIT", label: "datasource", all: () => entities().datasources?.list || [] },
    }[KIND];
    const find = id => all().find(x => idOf(x) === id);
    const out = [];
    for (const id of IDS) {
        const entity = find(id);
        if (!entity) { out.push({ id, error: `${label} ${id} not found` }); continue; }
        const r = { id, name: name(entity) };
        out.push(r);
        // One at a time: these sagas are takeLatest, so a second dispatch cancels the first and the
        // editor keeps showing an entity the server no longer has.
        window.__store.dispatch({ type, payload: { ...r } });
        for (const end = Date.now() + WAIT_MS; Date.now() < end && find(id);) await new Promise(res => setTimeout(res, 50));
        if (find(id)) r.error = `the editor did not delete this ${label}`;
        else r.deleted = true;
    }
    return out;
})()
