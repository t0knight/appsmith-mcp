// Save one JS object body the way the editor does, and confirm it against the server. Included
// in update_js_objects.js and patch_js_objects.js (see __init__.py). Resolves to
// { persisted, functionNames, error? }.
//
// The save behind UPDATE_JS_ACTION_BODY_INIT is debounced across ALL JS objects, so of two
// dispatches in a row only the last is saved: callers must await one object before the next. The
// reducer shows the new body before anything is sent, so only the server's copy tells it is saved.
async (id, body) => {
    const store = window.__store;
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    const find = () => (store.getState().entities.jsActions || []).find(j => j.config?.id === id);
    const names = () => (find()?.config.actions || []).map(a => a.name);
    const lf = text => String(text).replace(/\r\n/g, "\n");
    const pageId = find()?.config.pageId || store.getState().entities.pageList?.currentPageId;
    const savedBody = async () => {
        try {
            const r = await fetch(`/api/v1/collections/actions?pageId=${pageId}`, { credentials: "include", headers: { Accept: "application/json" } });
            return ((await r.json()).data || []).find(c => c.id === id)?.body;
        } catch (e) { return undefined; }
    };

    const end = Date.now() + SAVE_WAIT_MS;
    store.dispatch({ type: "UPDATE_JS_ACTION_BODY_INIT", payload: { id, body, isReplay: false } });
    let persisted = false;
    while (!persisted && Date.now() < end) {
        await sleep(200);
        persisted = lf(await savedBody()) === lf(body);
    }
    if (!persisted) {
        return { persisted, functionNames: names(),
                 error: "save not confirmed: the server does not have the new code. Read the object again before retrying" };
    }
    // The editor adds and removes the member functions after the save: wait for a stable list.
    for (let last = null, since = Date.now(); Date.now() < end && Date.now() - since < 400; await sleep(100)) {
        const now = names().join();
        if (now !== last || find()?.isLoading) { last = now; since = Date.now(); }
    }
    return { persisted, functionNames: names() };
}
