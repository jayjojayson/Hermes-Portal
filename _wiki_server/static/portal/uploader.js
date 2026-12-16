/*
 * Hermes Portal – gemeinsamer Uploader für Explorer und Chat.
 *
 *  - Mehrere Dateien und komplette Ordner (inkl. Unterordner)
 *  - Drag & Drop von Ordnern (webkitGetAsEntry)
 *  - Aufteilung in mehrere Requests (große Ordner, Proxy-Limits)
 *  - Fortschrittsanzeige über XMLHttpRequest
 *
 * Der Server (Endpoint mit ``_store_uploads``) erwartet die Felder
 * ``files`` + ``relpaths`` (gleiche Reihenfolge), optional ``extract=1``
 * und ``top_map`` (JSON), damit ein Ordner über mehrere Requests hinweg im
 * selben Zielordner landet.
 */
(function () {
    'use strict';

    var BATCH_MAX_FILES = 40;
    var BATCH_MAX_BYTES = 48 * 1024 * 1024;

    function url(p) { return (window.hpUrl ? window.hpUrl(p) : p); }

    /** Dateien aus einem <input type=file> (auch webkitdirectory) einsammeln. */
    function fromFileList(fileList) {
        var out = [];
        for (var i = 0; i < (fileList || []).length; i++) {
            var f = fileList[i];
            out.push({ file: f, relpath: f.webkitRelativePath || f.name });
        }
        return out;
    }

    function readAllEntries(reader) {
        // readEntries liefert pro Aufruf max. ~100 Einträge → wiederholen bis leer.
        return new Promise(function (resolve, reject) {
            var all = [];
            (function next() {
                reader.readEntries(function (batch) {
                    if (!batch.length) return resolve(all);
                    all = all.concat(Array.prototype.slice.call(batch));
                    next();
                }, reject);
            })();
        });
    }

    function walkEntry(entry, prefix, out) {
        if (entry.isFile) {
            return new Promise(function (resolve) {
                entry.file(function (f) {
                    out.push({ file: f, relpath: prefix + f.name });
                    resolve();
                }, function () { resolve(); });
            });
        }
        if (entry.isDirectory) {
            return readAllEntries(entry.createReader()).then(function (children) {
                var p = Promise.resolve();
                children.forEach(function (c) {
                    p = p.then(function () { return walkEntry(c, prefix + entry.name + '/', out); });
                });
                return p;
            });
        }
        return Promise.resolve();
    }

    /** Drag & Drop: Dateien UND Ordner (rekursiv) einsammeln. */
    function fromDataTransfer(dt) {
        var items = dt && dt.items ? Array.prototype.slice.call(dt.items) : [];
        var entries = items.map(function (it) {
            return (it.kind === 'file' && it.webkitGetAsEntry) ? it.webkitGetAsEntry() : null;
        }).filter(Boolean);
        if (!entries.length) {
            return Promise.resolve(fromFileList(dt ? dt.files : []));
        }
        var out = [];
        var p = Promise.resolve();
        entries.forEach(function (e) {
            p = p.then(function () { return walkEntry(e, '', out); });
        });
        return p.then(function () { return out; });
    }

    function hasArchives(items) {
        return items.some(function (it) {
            return /\.(zip|tar|tgz|tbz2|txz|tar\.gz|tar\.bz2|tar\.xz)$/i.test(it.file.name);
        });
    }

    function makeBatches(items) {
        var batches = [], cur = [], bytes = 0;
        items.forEach(function (it) {
            if (cur.length && (cur.length >= BATCH_MAX_FILES || bytes + it.file.size > BATCH_MAX_BYTES)) {
                batches.push(cur); cur = []; bytes = 0;
            }
            cur.push(it); bytes += it.file.size;
        });
        if (cur.length) batches.push(cur);
        return batches;
    }

    function sendBatch(endpoint, fields, batch, topMap, onBytes) {
        return new Promise(function (resolve, reject) {
            var fd = new FormData();
            Object.keys(fields || {}).forEach(function (k) { fd.append(k, fields[k]); });
            fd.append('top_map', JSON.stringify(topMap));
            batch.forEach(function (it) {
                fd.append('files', it.file, it.file.name);
                fd.append('relpaths', it.relpath || it.file.name);
            });
            var xhr = new XMLHttpRequest();
            xhr.open('POST', url(endpoint));
            xhr.setRequestHeader('X-Requested-With', 'fetch');
            xhr.upload.onprogress = function (ev) { if (ev.lengthComputable) onBytes(ev.loaded); };
            xhr.onload = function () {
                var body = null;
                try { body = JSON.parse(xhr.responseText); } catch (e) { /* ignore */ }
                if (xhr.status >= 200 && xhr.status < 300 && body) return resolve(body);
                if (body && (body.saved || body.extracted)) return resolve(body);
                reject(new Error((body && (body.error || (body.errors || []).join('; '))) ||
                                 ('HTTP ' + xhr.status + (xhr.status === 413 ? ' – Datei zu groß für den Server/Proxy' : ''))));
            };
            xhr.onerror = function () { reject(new Error('Netzwerkfehler beim Upload')); };
            xhr.send(fd);
        });
    }

    /**
     * Lädt ``items`` hoch. opts: {endpoint, fields, onProgress(pct, doneFiles, totalFiles)}
     * Liefert {saved, extracted, errors[], folders[]}.
     */
    function upload(items, opts) {
        opts = opts || {};
        var total = items.reduce(function (s, it) { return s + it.file.size; }, 0) || 1;
        var batches = makeBatches(items);
        var done = 0, doneFiles = 0, topMap = {};
        var summary = { saved: 0, extracted: 0, errors: [], folders: [] };
        var p = Promise.resolve();
        batches.forEach(function (batch) {
            p = p.then(function () {
                var batchBytes = batch.reduce(function (s, it) { return s + it.file.size; }, 0);
                return sendBatch(opts.endpoint, opts.fields, batch, topMap, function (loaded) {
                    if (opts.onProgress) {
                        opts.onProgress(Math.min(99, Math.round(100 * (done + Math.min(loaded, batchBytes)) / total)),
                                        doneFiles, items.length);
                    }
                }).then(function (res) {
                    done += batchBytes;
                    doneFiles += batch.length;
                    topMap = res.top_map || topMap;
                    summary.saved += res.saved || 0;
                    summary.extracted += res.extracted || 0;
                    summary.errors = summary.errors.concat(res.errors || []);
                    (res.folders || []).forEach(function (f) {
                        if (summary.folders.indexOf(f) < 0) summary.folders.push(f);
                    });
                    if (opts.onProgress) opts.onProgress(Math.round(100 * done / total), doneFiles, items.length);
                });
            });
        });
        return p.then(function () { return summary; });
    }

    window.HPUploader = {
        fromFileList: fromFileList,
        fromDataTransfer: fromDataTransfer,
        hasArchives: hasArchives,
        upload: upload,
    };
})();
