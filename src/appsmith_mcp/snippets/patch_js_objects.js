(async () => {
    const saveJsBody = __SAVE_JS_BODY__;
    const out = [];
    const work = new Map();  // target id -> { body, results }: edits of one object build on each other
    for (const e of EDITS) {
        const r = { target_id: e.target_id };
        if (!e.old) { out.push({ ...r, error: "`old` is empty" }); continue; }

        const col = (window.__store.getState().entities.jsActions || []).find(j => j.config?.id === e.target_id);
        if (!col) { out.push({ ...r, error: "js object not found" }); continue; }

        const source = work.get(e.target_id)?.body ?? col.config?.body;
        if (typeof source !== "string") {
            out.push({ ...r, error: "target code is not a string" });
            continue;
        }

        const count = source.split(e.old).length - 1;
        if (count === 0) {
            out.push({ ...r, error: "`old` not found in target code" });
            continue;
        }
        if (count > 1 && !e.replace_all) {
            out.push({ ...r, error: `\`old\` matches ${count} times; pass replace_all to replace every occurrence` });
            continue;
        }
        const replacements = e.replace_all ? count : 1;
        const updated = e.replace_all
            ? source.split(e.old).join(e.new)
            : source.slice(0, source.indexOf(e.old)) + e.new + source.slice(source.indexOf(e.old) + e.old.length);

        const result = { ...r, name: col.config?.name, replacements };
        out.push(result);
        work.set(e.target_id, { body: updated, results: [...(work.get(e.target_id)?.results || []), result] });
    }
    for (const [id, { body, results }] of work) {
        const saved = await saveJsBody(id, body);
        for (const result of results) Object.assign(result, saved);
    }
    return out;
})()
