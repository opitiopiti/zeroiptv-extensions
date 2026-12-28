var UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
var SAFARI_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15";
var BASE = "https://www.vidy.st";
var TMDB_API = "https://db.wecollege.net/3";
var VIDY_API = "https://api.wecollege.net";
var VIDY_SUBS = "https://subtitles.vidy.st/search";
var OS_SUBS = "https://opensubtitles-v3.strem.io/subtitles";
var FLICX_BASE = "https://fli.cx";
var GREYBOX_BASE = "https://greyboxtv.stream";
var PUNKFLIX_BASE = "https://punkflix.net";
var PUNKFLIX_REF = "https://player.cinezo.live/";
var PLAVIO_API = "https://hd.plavio.site/stream";
var PLAVIO_STUB = "hd.plavio.site/";
var BAD_DUB_RE = /\b(?:hindi|hin|tamil|tam|telugu|tel|kannada|kan|malayalam|mal|punjabi|marathi|bengali|russian|rus|ukrainian|ukr|dubbed|dual[\s.-]?audio|multi)\b/i;
var Q_2160_RE = /\b(?:2160p?|4k|uhd)\b/i;
var Q_1440_RE = /\b(?:1440p?|2k|qhd)\b/i;
var Q_1080_RE = /\b(?:1080p?|fhd|fullhd)\b/i;
var Q_720_RE = /\b(?:720p?|hd)\b/i;
var Q_480_RE = /\b(?:480p?|sd)\b/i;
var Q_360_RE = /\b360p?\b/i;
var B64_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
var MAGIC = [109, 118, 109, 49];

function vidyHeaders() {
    return {
        ["User-Agent"]: UA,
        ["Referer"]: BASE + "/",
        ["Origin"]: BASE
    };
}

function getText(url, headers) {
    return fetch(url, {
        method: "GET",
        headers: headers || {
            ["User-Agent"]: UA
        }
    }).then(function(r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.text();
    });
}

function b64UrlToBytes(input) {
    var s = String(input || "").replace(/-/g, "+").replace(/_/g, "/").replace(/\s+/g, "");
    while (s.length % 4 !== 0) s += "=";
    var out = [];
    for (var i = 0; i < s.length; i += 4) {
        var c0 = B64_CHARS.indexOf(s.charAt(i));
        var c1 = B64_CHARS.indexOf(s.charAt(i + 1));
        var ch2 = s.charAt(i + 2);
        var ch3 = s.charAt(i + 3);
        var c2 = ch2 === "=" ? 0 : B64_CHARS.indexOf(ch2);
        var c3 = ch3 === "=" ? 0 : B64_CHARS.indexOf(ch3);
        if (c0 < 0 || c1 < 0 || c2 < 0 || c3 < 0) return null;
        var n = (c0 << 18) | (c1 << 12) | (c2 << 6) | c3;
        out.push((n >>> 16) & 255);
        if (ch2 !== "=") out.push((n >>> 8) & 255);
        if (ch3 !== "=") out.push(n & 255);
    }
    return out;
}

function bytesToUtf8(bytes, offset) {
    var out = "";
    var i = offset || 0;
    var len = bytes.length;
    while (i < len) {
        var b0 = bytes[i++];
        if (b0 < 128) {
            out += String.fromCharCode(b0);
        } else if ((b0 & 224) === 192 && i < len) {
            var b1 = bytes[i++];
            out += String.fromCharCode(((b0 & 31) << 6) | (b1 & 63));
        } else if ((b0 & 240) === 224 && i + 1 < len) {
            var c1 = bytes[i++];
            var c2 = bytes[i++];
            out += String.fromCharCode(((b0 & 15) << 12) | ((c1 & 63) << 6) | (c2 & 63));
        } else if ((b0 & 248) === 240 && i + 2 < len) {
            var d1 = bytes[i++];
            var d2 = bytes[i++];
            var d3 = bytes[i++];
            var cp = (((b0 & 7) << 18) | ((d1 & 63) << 12) | ((d2 & 63) << 6) | (d3 & 63)) - 65536;
            out += String.fromCharCode(55296 + (cp >> 10), 56320 + (cp & 1023));
        }
    }
    return out;
}

function mix32(e) {
    e = e >>> 0;
    e = (e ^ (e >>> 16)) >>> 0;
    e = Math.imul(e, 2246822507) >>> 0;
    e = (e ^ (e >>> 13)) >>> 0;
    e = Math.imul(e, 3266489909) >>> 0;
    return (e ^ (e >>> 16)) >>> 0;
}

function rotl32(e, t) {
    e = e >>> 0;
    t = t & 31;
    return t === 0 ? e : ((e << t) | (e >>> (32 - t))) >>> 0;
}

function vidyDecrypt(b64, seed, mediaId) {
    var data = b64UrlToBytes(b64);
    if (!data || data.length < 4) throw new Error("bad payload");
    var h = 2166136261 >>> 0;
    for (var si = 0; si < seed.length; si++) {
        h = Math.imul((h ^ seed.charCodeAt(si)) >>> 0, 16777619) >>> 0;
    }
    var s = mix32((mix32(h) ^ mix32(((Number(mediaId) >>> 0) ^ 2654435769) >>> 0)) >>> 0);
    var slots = new Array(61);
    var present = {};
    for (var idx = 0; idx < 8; idx++) {
        var t = s % 61;
        s = rotl32((s + 2654435769) >>> 0, 7 + (idx & 7));
        slots[t] = (s ^ mix32(s)) >>> 0;
        present[t] = 1;
        s = mix32((s + t) >>> 0);
    }
    var acc = mix32((2779096485 ^ s) >>> 0);
    var ks = new Array(data.length);
    var n = 0;
    var pos = 0;
    while (pos < data.length) {
        var d = acc % 61;
        var r = present[d] ? 4294967295 : 0;
        var iv = (slots[d] || 0) >>> 0;
        var s2 = (iv ^ (Math.imul(2654435769, (n + 1) >>> 0) >>> 0)) >>> 0;
        var lv = (((acc ^ s2) >>> 0) | ((acc & s2 & r) >>> 0)) >>> 0;
        lv = (rotl32((lv + acc) >>> 0, d & 31) ^ rotl32(acc, (Math.imul(d, 7) >>> 0) & 31)) >>> 0;
        acc = mix32((lv + 2654435769) >>> 0);
        slots[d] = acc;
        present[d] = 1;
        n++;
        ks[pos++] = acc & 255;
        if (pos < data.length) ks[pos++] = (acc >>> 8) & 255;
        if (pos < data.length) ks[pos++] = (acc >>> 16) & 255;
        if (pos < data.length) ks[pos++] = (acc >>> 24) & 255;
    }
    for (var k = 0; k < data.length; k++) data[k] = data[k] ^ ks[k];
    for (var m = 0; m < 4; m++) {
        if (data[m] !== MAGIC[m]) throw new Error("bad magic");
    }
    return bytesToUtf8(data, 4);
}

function parseQualityNum(label) {
    var s = String(label || "");
    if (Q_2160_RE.test(s)) return 2160;
    if (Q_1440_RE.test(s)) return 1440;
    if (Q_1080_RE.test(s)) return 1080;
    if (Q_720_RE.test(s)) return 720;
    if (Q_480_RE.test(s)) return 480;
    if (Q_360_RE.test(s)) return 360;
    return 0;
}

function isOriginalLang(name, title) {
    return !BAD_DUB_RE.test(String(name || "") + " " + String(title || ""));
}

function resolveMeta(rawId, isTv) {
    var idStr = String(rawId || "").trim();
    if (/^tt\d+$/i.test(idStr)) {
        return getText(TMDB_API + "/find/" + encodeURIComponent(idStr) + "?external_source=imdb_id&language=en-US", vidyHeaders()).then(function(body) {
            var j = JSON.parse(body);
            var arr = isTv ? (j.tv_results || j.movie_results || []) : (j.movie_results || j.tv_results || []);
            var row = arr[0] || null;
            if (!row || !row.id) return {
                imdbId: idStr,
                tmdbId: 0,
                title: "",
                year: "",
                totalSeasons: ""
            };
            var dateStr = isTv ? (row.first_air_date || "") : (row.release_date || "");
            return {
                imdbId: idStr,
                tmdbId: Number(row.id) || 0,
                title: String(isTv ? (row.original_name || row.name || "") : (row.original_title || row.title || "")).trim(),
                year: dateStr ? dateStr.slice(0, 4) : "",
                totalSeasons: ""
            };
        }).catch(function() {
            return {
                imdbId: idStr,
                tmdbId: 0,
                title: "",
                year: "",
                totalSeasons: ""
            };
        });
    }
    var numId = parseInt(idStr, 10) || 0;
    if (numId <= 0) return Promise.resolve({
        imdbId: "",
        tmdbId: 0,
        title: "",
        year: "",
        totalSeasons: ""
    });
    var kind = isTv ? "tv" : "movie";
    return getText(TMDB_API + "/" + kind + "/" + numId + "?append_to_response=external_ids&language=en-US", vidyHeaders()).then(function(body) {
        var j = JSON.parse(body);
        var ext = j.external_ids || {};
        var dateStr = isTv ? (j.first_air_date || "") : (j.release_date || "");
        return {
            imdbId: String(ext.imdb_id || "").trim(),
            tmdbId: numId,
            title: String(isTv ? (j.original_name || j.name || "") : (j.original_title || j.title || "")).trim(),
            year: dateStr ? dateStr.slice(0, 4) : "",
            totalSeasons: j.number_of_seasons ? String(j.number_of_seasons) : ""
        };
    }).catch(function() {
        return {
            imdbId: "",
            tmdbId: numId,
            title: "",
            year: "",
            totalSeasons: ""
        };
    });
}

function fetchTurkishSubtitles(imdbId, isTv, season, episode) {
    return Promise.resolve([]);
}

function fetchVidyCity(city, seed, meta, isTv, season, episode, prio) {
    var q = [];
    if (meta.title) q.push("title=" + encodeURIComponent(meta.title));
    q.push("mediaType=" + (isTv ? "tv" : "movie"));
    if (meta.year) q.push("year=" + encodeURIComponent(meta.year));
    if (isTv) {
        if (meta.totalSeasons) q.push("totalSeasons=" + encodeURIComponent(meta.totalSeasons));
        q.push("seasonId=" + encodeURIComponent(String(season)));
        q.push("episodeId=" + encodeURIComponent(String(episode)));
    }
    q.push("tmdbId=" + encodeURIComponent(String(meta.tmdbId)));
    if (meta.imdbId) q.push("imdbId=" + encodeURIComponent(meta.imdbId));
    q.push("enc=2");
    q.push("seed=" + encodeURIComponent(seed));
    return getText(VIDY_API + "/" + city + "/sources?" + q.join("&"), vidyHeaders()).then(function(raw) {
        var trimmed = String(raw || "").trim();
        var enc = trimmed.charAt(0) === "\"" ? JSON.parse(trimmed) : trimmed;
        var dec = JSON.parse(vidyDecrypt(enc, seed, meta.tmdbId));
        var srcs = dec.sources || [];
        var out = [];
        for (var i = 0; i < srcs.length; i++) {
            var item = srcs[i] || {};
            var url = String(item.url || "").trim();
            if (!/^https?:\/\//i.test(url)) continue;
            var qLabel = String(item.quality || "").trim();
            if (!isOriginalLang(qLabel, "")) continue;
            var qNum = parseQualityNum(qLabel);
            if (qNum === 0 && prio > 0 && (/auto/i.test(qLabel) || !qLabel)) qNum = 1080;
            if (qNum < 720) continue;
            out.push({
                url: url,
                qNum: qNum,
                quality: qNum + "p",
                title: "BigBullApp Premium - Orijinal " + (qNum >= 2160 ? "4K" : (qNum + "p")) + " [HLS]",
                headers: vidyHeaders(),
                prio: prio
            });
        }
        return out;
    }).catch(function() {
        return [];
    });
}

function fetchVidyStreams(meta, isTv, season, episode) {
    if (!meta.tmdbId) return Promise.resolve([]);
    return getText(VIDY_API + "/seed?mediaId=" + meta.tmdbId, vidyHeaders()).then(function(raw) {
        var seed = String((JSON.parse(raw) || {}).seed || "").trim();
        if (!seed) return [];
        return Promise.all([fetchVidyCity("miami", seed, meta, isTv, season, episode, 0), fetchVidyCity("boise", seed, meta, isTv, season, episode, 0)]).then(function(primary) {
            var merged = (primary[0] || []).concat(primary[1] || []);
            if (merged.length) return merged;
            return Promise.all([fetchVidyCity("portland", seed, meta, isTv, season, episode, 1), fetchVidyCity("phoenix", seed, meta, isTv, season, episode, 1), fetchVidyCity("seattle", seed, meta, isTv, season, episode, 1)]).then(function(fb) {
                return (fb[0] || []).concat(fb[1] || [], fb[2] || []);
            });
        });
    }).catch(function() {
        return [];
    });
}

function fetchFlicxStreams(imdbId, isTv, season, episode) {
    if (!imdbId) return Promise.resolve([]);
    var url = FLICX_BASE + "/api/sources/" + encodeURIComponent(imdbId) + (isTv ? ("?s=" + season + "&e=" + episode) : "");
    var hdrs = {
        ["User-Agent"]: SAFARI_UA,
        ["Referer"]: FLICX_BASE + "/",
        ["Accept"]: "application/json, text/plain, */*"
    };
    return getText(url, hdrs).then(function(raw) {
        var list = (JSON.parse(raw) || {}).sources || [];
        var out = [];
        for (var i = 0; i < list.length; i++) {
            var s = list[i] || {};
            if (!s.has) continue;
            var src = String(s.src || "").trim();
            var sUrl = /^https?:\/\//i.test(src) ? src : (src.indexOf("//") === 0 ? ("https:" + src) : (src.charAt(0) === "/" ? (FLICX_BASE + src) : ""));
            if (!sUrl) continue;
            var nm = String(s.name || "Flicx").trim();
            var ql = String(s.quality || "").trim();
            if (!isOriginalLang(nm, ql)) continue;
            var qNum = parseQualityNum(ql) || 1080;
            if (qNum < 720) continue;
            out.push({
                url: sUrl,
                qNum: qNum,
                quality: qNum + "p",
                title: "BigBullApp Premium - " + nm + " " + (qNum >= 2160 ? "4K" : (qNum + "p")) + " [HLS]",
                headers: hdrs,
                prio: 1
            });
        }
        return out;
    }).catch(function() {
        return [];
    });
}

function fetchPunkflixStreams(tmdbId, isTv, season, episode) {
    if (!tmdbId) return Promise.resolve([]);
    var path = isTv ? ("tv/" + tmdbId + "/" + season + "/" + episode + ".json") : ("movie/" + tmdbId + ".json");
    var hdrs = {
        ["User-Agent"]: UA,
        ["Referer"]: PUNKFLIX_REF
    };
    return getText(PUNKFLIX_BASE + "/" + path, hdrs).then(function(raw) {
        var j = JSON.parse(raw) || {};
        var st = j.stream || {};
        var res = String((j.quality && j.quality.resolution) || "");
        var qNum = (res.indexOf("3840") === 0 || res.indexOf("2160") === 0) ? 2160 : (parseQualityNum(res) || 1080);
        if (qNum < 720) return [];
        var out = [];
        var hls = String(st.hls || st.original || "").trim();
        if (/^https?:\/\//i.test(hls)) {
            out.push({
                url: hls,
                qNum: qNum,
                quality: qNum + "p",
                title: "BigBullApp Premium - Punkflix " + (qNum >= 2160 ? "4K" : (qNum + "p")) + " [HLS]",
                headers: hdrs,
                prio: 1
            });
        }
        var remux = String(st.remux || "").trim();
        if (/^https?:\/\//i.test(remux) && remux !== hls) {
            out.push({
                url: remux,
                qNum: qNum,
                quality: qNum + "p",
                title: "BigBullApp Premium - Punkflix " + (qNum >= 2160 ? "4K" : (qNum + "p")) + " Remux",
                headers: hdrs,
                prio: 2
            });
        }
        return out;
    }).catch(function() {
        return [];
    });
}

function fetchGreyboxStreams(tmdbId, isTv, season, episode) {
    if (!tmdbId) return Promise.resolve([]);
    var qs = isTv ? ("media=tv&id=" + tmdbId + "&season=" + season + "&episode=" + episode) : ("media=movie&id=" + tmdbId);
    var hdrs = {
        ["User-Agent"]: UA,
        ["Referer"]: GREYBOX_BASE + "/"
    };
    return getText(GREYBOX_BASE + "/api/downloads?" + qs, hdrs).then(function(raw) {
        var rows = (JSON.parse(raw) || {}).rows || [];
        var picks = [];
        for (var i = 0; i < rows.length; i++) {
            var r = rows[i] || {};
            var tok = String(r.id || "").trim();
            var ql = String(r.quality || "").trim();
            var src = String(r.source || "").trim();
            if (!tok || !isOriginalLang(src + " " + String(r.label || ""), ql)) continue;
            var qNum = parseQualityNum(ql);
            if (qNum < 720) continue;
            picks.push({
                tok: tok,
                qNum: qNum,
                size: String(r.size || "").trim()
            });
        }
        picks.sort(function(a, b) {
            return b.qNum - a.qNum;
        });
        picks = picks.slice(0, 3);
        return Promise.all(picks.map(function(pk) {
            return getText(GREYBOX_BASE + "/api/downloads/file?t=" + encodeURIComponent(pk.tok), hdrs).then(function(fRaw) {
                var u = String((JSON.parse(fRaw) || {}).url || "").trim();
                if (!/^https?:\/\//i.test(u)) return null;
                return {
                    url: u,
                    qNum: pk.qNum,
                    quality: pk.qNum + "p",
                    title: "BigBullApp Premium - GreyBox " + (pk.qNum >= 2160 ? "4K" : (pk.qNum + "p")) + (pk.size ? (" [" + pk.size + "]") : ""),
                    headers: hdrs,
                    prio: 2
                };
            }).catch(function() {
                return null;
            });
        })).then(function(arr) {
            var out = [];
            for (var j = 0; j < arr.length; j++)
                if (arr[j]) out.push(arr[j]);
            return out;
        });
    }).catch(function() {
        return [];
    });
}

function fetchPlavioStreams(imdbId, isTv, season, episode) {
    if (!imdbId) return Promise.resolve([]);
    var path = isTv ? ("series/" + imdbId + ":" + season + ":" + episode + ".json") : ("movie/" + imdbId + ".json");
    return getText(PLAVIO_API + "/" + path, {
        ["User-Agent"]: UA
    }).then(function(raw) {
        var list = (JSON.parse(raw) || {}).streams || [];
        var out = [];
        for (var i = 0; i < list.length; i++) {
            var s = list[i] || {};
            var url = String(s.url || "").trim();
            if (!/^https?:\/\//i.test(url)) continue;
            if (url.toLowerCase().indexOf(PLAVIO_STUB) !== -1) continue;
            var nm = String(s.name || "").replace(/\s+/g, " ").trim();
            var tl = String(s.title || "").replace(/\s+/g, " ").trim();
            if (!isOriginalLang(nm, tl)) continue;
            var qNum = parseQualityNum(nm + " " + tl);
            if (qNum < 720) continue;
            var reqHdr = (s.behaviorHints && s.behaviorHints.proxyHeaders && s.behaviorHints.proxyHeaders.request) || {};
            var hdrs = {
                ["User-Agent"]: UA
            };
            for (var k in reqHdr) {
                if (Object.prototype.hasOwnProperty.call(reqHdr, k) && reqHdr[k]) hdrs[k] = String(reqHdr[k]);
            }
            var isHls = url.toLowerCase().indexOf(".m3u8") !== -1 || url.toLowerCase().indexOf("/hls") !== -1;
            out.push({
                url: url,
                qNum: qNum,
                quality: qNum + "p",
                title: "BigBullApp Premium - Yedek Orijinal " + (qNum >= 2160 ? "4K" : (qNum + "p")) + (isHls ? " [HLS]" : ""),
                headers: hdrs,
                prio: 2
            });
        }
        out.sort(function(a, b) {
            return b.qNum - a.qNum;
        });
        return out.slice(0, 4);
    }).catch(function() {
        return [];
    });
}

function getStreams(id, mediaType, season, episode) {
    var isTv = mediaType === "tv" || mediaType === "series";
    var sNum = Number(season) || 1;
    var eNum = Number(episode) || 1;
    var rawId = String(id || "").trim();
    var wantImdb = typeof __wantImdb !== "undefined" ? String(__wantImdb || "").trim() : "";
    var wantTmdb = typeof __tmdbId !== "undefined" ? String(__tmdbId || "").trim() : "";
    var effectiveId = /^tt\d+$/i.test(rawId) ? rawId : (/^tt\d+$/i.test(wantImdb) ? wantImdb : (/^\d+$/.test(rawId) ? rawId : (/^\d+$/.test(wantTmdb) ? wantTmdb : "")));
    if (!effectiveId) return Promise.resolve([]);
    var earlyImdb = /^tt\d+$/i.test(effectiveId) ? effectiveId : (/^tt\d+$/i.test(wantImdb) ? wantImdb : "");
    return resolveMeta(effectiveId, isTv).then(function(meta) {
        var imdbId = meta.imdbId || earlyImdb;
        if (!meta.tmdbId && /^\d+$/.test(wantTmdb) && Number(wantTmdb) > 0) {
            meta.tmdbId = Number(wantTmdb);
        }
        meta.imdbId = imdbId;
        var streamTask = Promise.all([fetchVidyStreams(meta, isTv, sNum, eNum), fetchFlicxStreams(imdbId, isTv, sNum, eNum), fetchPunkflixStreams(meta.tmdbId, isTv, sNum, eNum)]).then(function(parts) {
            var merged = (parts[0] || []).concat(parts[1] || [], parts[2] || []);
            if (merged.length) return merged;
            return Promise.all([fetchGreyboxStreams(meta.tmdbId, isTv, sNum, eNum), fetchPlavioStreams(imdbId, isTv, sNum, eNum)]).then(function(fb) {
                return (fb[0] || []).concat(fb[1] || []);
            });
        });
        return streamTask.then(function(all) {
            if (!all || !all.length) {
                if (typeof __stopRetry !== "undefined") __stopRetry = true;
                return [];
            }
            return fetchTurkishSubtitles(imdbId, isTv, sNum, eNum).then(function(subs) {
                all.sort(function(a, b) {
                    if (b.qNum !== a.qNum) return b.qNum - a.qNum;
                    return a.prio - b.prio;
                });
                var seen = {};
                var out = [];
                for (var i = 0; i < all.length; i++) {
                    var row = all[i];
                    if (!row || !row.url || row.qNum < 720 || seen[row.url]) continue;
                    seen[row.url] = 1;
                    out.push({
                        name: "BigBullApp Premium",
                        title: row.title,
                        url: row.url,
                        quality: row.quality,
                        headers: row.headers,
                        subtitles: subs
                    });
                }
                return out;
            });
        });
    }).catch(function(err) {
        console.log("[bb-nuvio][bigbullpremium] " + (err && err.message ? err.message : String(err)));
        return [];
    });
}
module.exports = {
    getStreams
};
var __types = ["movie", "tv"];
var __scope = "";
var __preferImdb = true;
var __extSub = true;
var __aliasPool = [];
var __tmdbId = "";
var __wantImdb = "";
var __wantYear = 0;
var __wantRuntimeMin = 0;
var __wantIsTr = false;
var __wantLang = "";
var __wantTitle = "";
var __hasTrMeta = false;
var __wantMt = "";
var __wantSeason = 0;
var __wantEp = 0;
var __wantAbsEp = 0;
var __attOk = false;
var __attFatal = false;
var __stopRetry = false;
var __isLiveReq = false;

function __makeReqCtx() {
    return {
        aliasPool: [],
        tmdbId: "",
        wantImdb: "",
        wantYear: 0,
        wantRuntimeMin: 0,
        wantIsTr: false,
        wantLang: "",
        wantTitle: "",
        hasTrMeta: false,
        wantMt: "",
        wantSeason: 0,
        wantEp: 0,
        wantAbsEp: 0,
        attOk: false,
        attFatal: false,
        stopRetry: false,
        isLiveReq: false
    };
}
var __reqCtx = __makeReqCtx();
var __reqQueue = Promise.resolve();

function __syncReqGlobals(ctx) {
    var c = ctx || __makeReqCtx();
    __aliasPool = c.aliasPool;
    __tmdbId = c.tmdbId;
    __wantImdb = c.wantImdb;
    __wantYear = c.wantYear;
    __wantRuntimeMin = c.wantRuntimeMin;
    __wantIsTr = c.wantIsTr;
    __wantLang = c.wantLang || "";
    __wantTitle = c.wantTitle || "";
    __hasTrMeta = !!c.hasTrMeta;
    __wantMt = c.wantMt;
    __wantSeason = c.wantSeason;
    __wantEp = c.wantEp;
    __wantAbsEp = c.wantAbsEp;
    __attOk = c.attOk;
    __attFatal = c.attFatal;
    __stopRetry = c.stopRetry;
    __isLiveReq = !!c.isLiveReq;
}

function __withReqLock(fn) {
    var run = __reqQueue.then(function() {
        var prev = __reqCtx;
        __reqCtx = __makeReqCtx();
        __syncReqGlobals(__reqCtx);
        return Promise.resolve().then(function() {
            return fn(__reqCtx);
        }).then(function(res) {
            __reqCtx = prev;
            __syncReqGlobals(prev);
            return res;
        }, function(err) {
            __reqCtx = prev;
            __syncReqGlobals(prev);
            throw err;
        });
    });
    __reqQueue = run.then(function() {}, function() {});
    return run;
}
var __origFetch = typeof fetch === "function" ? fetch : null;

function __isMetaHost(u) {
    var s = String(u && typeof u === "object" && u.url ? u.url : (u || ""));
    return new RegExp("^https?:\\/\\/(?:katalog\\.bigbullapp\\.com|api\\.themoviedb\\.org|tmdb\\.elfhosted\\.com|v3-cinemeta\\.strem\\.io|www\\.wikidata\\.org|v3\\.sg\\.media-imdb\\.com|api\\.tvmaze\\.com)(?:\\/|:|\\?|$)", "i").test(s);
}

function __isSearchOrAsset(u) {
    var s = String(u || "");
    if (/^https?:\/\/[^/]+\/?(?:[?#]|$)/i.test(s)) return true;
    if (/[?&](?:s|q|query|search|arama)=|\/(?:arama|search|api\/search)\b/i.test(s)) return true;
    if (/\.(?:m3u8|mp4|vtt|srt|js|css|json|png|jpg|jpeg|webp|gif|txt)(?:\?|#|$)/i.test(s)) return true;
    return false;
}

function __extractSe(cleanPath, html) {
    var p = String(cleanPath || "");
    var m = /(?:^|[\/_-])s0*(\d{1,2})[._-]?e0*(\d{1,4})(?:$|[\/_.-])/i.exec(p) || /(?:^|[\/_-])(\d{1,2})-sezon-(\d{1,4})-bolum(?:$|[\/_.-])/i.exec(p) || /(?:^|[\/_-])sezon-(\d{1,2})[\/_-]bolum-(\d{1,4})(?:$|[\/_.-])/i.exec(p) || /(?:^|[\/_-])(\d{1,2})x0*(\d{1,4})(?:$|[\/_.-])/i.exec(p);
    if (m) return {
        s: parseInt(m[1], 10) || 0,
        e: parseInt(m[2], 10) || 0
    };
    var tm = /<title[^>]*>([^<]+)<\/title>/i.exec(String(html || ""));
    if (tm && tm[1]) {
        var tt = tm[1];
        if (!/\d+\s*[-\u2013]\s*\d+\s*\.?\s*b[o\u00f6]l[u\u00fc]m|t[u\u00fc]m\s+b[o\u00f6]l[u\u00fc]mler/i.test(tt)) {
            var m2 = /\b(\d{1,2})\s*\.?\s*sezon\s+(\d{1,4})\s*\.?\s*b[o\u00f6]l[u\u00fc]m\b/i.exec(tt) || /\bs0*(\d{1,2})\s*e0*(\d{1,4})\b/i.exec(tt);
            if (m2) return {
                s: parseInt(m2[1], 10) || 0,
                e: parseInt(m2[2], 10) || 0
            };
        }
    }
    return null;
}

function __b64Decode(str) {
    var s = String(str || "").replace(/-/g, "+").replace(/_/g, "/").replace(/[^A-Za-z0-9+/=]/g, "");
    if (!s) return "";
    var cs = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    var out = "",
        buf = 0,
        bits = 0;
    for (var i = 0; i < s.length; i++) {
        var ch = s.charAt(i);
        if (ch === "=") break;
        var v = cs.indexOf(ch);
        if (v < 0) continue;
        buf = (buf << 6) | v;
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            out += String.fromCharCode((buf >> bits) & 255);
        }
    }
    return out;
}

function __embedUrlMismatch(urlStr) {
    var u = String(urlStr || "");
    if (!u) return false;
    var emTmdb = new RegExp("^https?:\\/\\/(?:www\\.)?(?:vixsrc\\.to|vidfast\\.vc|primesrc\\.me|vidsrc\\.[a-z]+|vidlink\\.pro|vidking\\.net)\\/(?:api\\/|embed\\/)?(movie|tv)(?:\\/|\\?[^#]*\\btmdb=)(\\d+)(?=$|[\\/?&#])", "i").exec(u);
    if (emTmdb) {
        var emKind = emTmdb[1].toLowerCase();
        var emId = emTmdb[2];
        if (__wantMt === "tv" && emKind === "movie") return true;
        if (__wantMt === "movie" && emKind === "tv") return true;
        if (__tmdbId && /^\d+$/.test(__tmdbId) && emId !== __tmdbId) return true;
    }
    if (new RegExp("^https?:\\/\\/(?:www\\.)?(?:vixcloud\\.cc|vixsrc\\.to)\\/embed\\/", "i").test(u)) {
        var dm = /[?&]d=([^&#]+)/i.exec(u);
        if (dm && __wantMt === "tv" && __wantSeason >= 1 && __wantEp >= 1) {
            var dDec = "";
            try {
                dDec = __b64Decode(decodeURIComponent(dm[1]));
            } catch (e) {}
            var dse = /\bS0*(\d{1,2})\s*[:._-]?\s*E0*(\d{1,4})\b/i.exec(dDec);
            if (dse) {
                var ds = parseInt(dse[1], 10) || 0,
                    de = parseInt(dse[2], 10) || 0;
                var dOk = (ds === __wantSeason && de === __wantEp) || (__wantAbsEp > 0 && ds === 1 && de === __wantAbsEp);
                if (!dOk) return true;
            }
        }
        if (new RegExp("^https?:\\/\\/(?:www\\.)?vixsrc\\.to\\/embed\\/", "i").test(u) && __aliasPool.length > 0 && (__hasTrMeta || __aliasPool.length >= 2)) {
            var tmP = /[?&]t=([^&#]+)/i.exec(u);
            if (tmP) {
                var tDec = "";
                try {
                    tDec = __b64Decode(decodeURIComponent(tmP[1]));
                } catch (e) {}
                if (tDec && /[A-Za-z]/.test(tDec) && !__tailOk(tDec, "")) return true;
            }
        }
    }
    return false;
}

function __pageMismatch(urlStr, body) {
    if (__embedUrlMismatch(urlStr)) return true;
    var s = String(body || "");
    if (!s || s.indexOf("<") === -1 || __isSearchOrAsset(urlStr)) return false;
    var cleanU = String(urlStr || "").split(/[?#]/)[0];
    var cleanPath = cleanU.replace(/^https?:\/\/[^/]+/i, "");
    var ptM = /<title[^>]*>([^<]{1,180})<\/title>/i.exec(s);
    var pageTitle = ptM && ptM[1] ? __decodeEnt(ptM[1]).replace(/\s+/g, " ").trim() : "";
    if (/%[0-9a-f]{2}/i.test(pageTitle)) {
        try {
            pageTitle = decodeURIComponent(pageTitle);
        } catch (e) {}
    }
    var h1M = /<h1[^>]*>([\s\S]{1,180}?)<\/h1>/i.exec(s);
    var h1Text = h1M && h1M[1] ? __decodeEnt(h1M[1].replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim() : "";
    var hasRightImdb = false;
    if (/^tt\d+$/.test(__wantImdb)) {
        var imRe = new RegExp("imdb\\.com\\/title\\/(tt\\d{6,9})", "gi"),
            imm, imMap = {},
            imList = [];
        while ((imm = imRe.exec(s)) !== null) {
            var tid = imm[1].toLowerCase();
            if (tid === "tt1234567") continue;
            if (tid === __wantImdb) hasRightImdb = true;
            if (!imMap[tid]) {
                imMap[tid] = 1;
                imList.push(tid);
            }
        }
        if (imList.length === 1 && imList[0] !== __wantImdb) return true;
        var hdrTts = (pageTitle + " " + h1Text).match(/\btt\d{6,9}\b/gi) || [];
        var wrongHdrTt = false;
        for (var hi = 0; hi < hdrTts.length; hi++) {
            var htid = hdrTts[hi].toLowerCase();
            if (htid === "tt1234567") continue;
            if (htid === __wantImdb) hasRightImdb = true;
            else wrongHdrTt = true;
        }
        if (wrongHdrTt && !hasRightImdb) return true;
    }
    var wantHasCanli = false;
    for (var ci = 0; ci < __aliasPool.length; ci++) {
        if (__aliasPool[ci] && __aliasPool[ci].indexOf("canli") !== -1) {
            wantHasCanli = true;
            break;
        }
    }
    if (!wantHasCanli && (/\/canli[-_]?yayin(?:\/|$)/i.test(cleanPath) || /\bcanl[\u0131i]\s*yay[\u0131i]n\b/i.test(pageTitle))) {
        return true;
    }
    if (__wantMt === "tv" && __wantSeason >= 1 && __wantEp >= 1) {
        var se = __extractSe(cleanPath, s);
        if (se && se.s >= 1 && se.e >= 1) {
            var seOk = (se.s === __wantSeason && se.e === __wantEp) || (__wantAbsEp > 0 && se.s === 1 && se.e === __wantAbsEp);
            if (!seOk) return true;
        }
    }
    if (__wantMt === "movie") {
        var mSe = __extractSe(cleanPath, s);
        if (mSe && mSe.s >= 1 && mSe.e >= 1) return true;
        if (/"@type"\s*:\s*"TVSeries"/i.test(s) && !/"@type"\s*:\s*"Movie"/i.test(s)) return true;
    } else if (__wantMt === "tv") {
        if (/"@type"\s*:\s*"Movie"/i.test(s) && !/"@type"\s*:\s*"TV(?:Series|Episode)"/i.test(s) && /\b(?:movie\s+\d+|the\s+movie)\b/i.test(pageTitle + " " + h1Text)) {
            return true;
        }
    }
    if (__wantMt === "movie" && __wantYear >= 1900) {
        var um = /(?:^|\/)([a-z0-9-]+)-((?:19|20)\d{2})(?:-(?:izle|film|filmi|hd|full|turkce|dublaj|altyazili|online|tek-parca))?(?:\.html)?\/?$/i.exec(cleanU);
        if (um && um[2] && !__yearInTargets(um[2], "") && Math.abs(Number(um[2]) - __wantYear) > 1) return true;
        var tm = /<title[^>]*>[^<]*?\(\s*((?:19|20)\d{2})\s*\)[^<]*<\/title>/i.exec(s);
        if (tm && tm[1] && !__yearInTargets(tm[1], "") && Math.abs(Number(tm[1]) - __wantYear) > 1) return true;
        if (pageTitle) {
            var ptNoRes = pageTitle.replace(/\b\d{3,4}\s*[x\u00d7]\s*\d{3,4}\b/gi, " ");
            var ptyRe = /(?:^|[^0-9])((?:19|20)\d{2})(?=$|[^0-9])/g,
                ptym;
            while ((ptym = ptyRe.exec(ptNoRes)) !== null) {
                var pty = Number(ptym[1]);
                if (pty < 1920 || pty > 2030) continue;
                if (!__yearInTargets(ptym[1], "") && Math.abs(pty - __wantYear) > 1) return true;
            }
        }
        var ym1 = /((?:19|20)\d{2})\s*(?:y[\u0131i]l[\u0131i]\s*film|yap[\u0131i]m[\u0131i])/i.exec(s);
        if (ym1 && ym1[1] && !__yearInTargets(ym1[1], "") && Math.abs(Number(ym1[1]) - __wantYear) > 1) return true;
        var ym2 = /href="[^"]*\/(?:yil|yapim-yili|year)\/((?:19|20)\d{2})\/?"[^>]*rel="tag"/i.exec(s);
        if (ym2 && ym2[1] && !__yearInTargets(ym2[1], "") && Math.abs(Number(ym2[1]) - __wantYear) > 1) return true;
        var ym3 = /<meta[^>]+(?:name|property)=["'](?:description|og:description)["'][^>]+content=["'][^"']{0,100}\(\s*((?:19|20)\d{2})\s*\)/i.exec(s);
        if (ym3 && ym3[1] && !__yearInTargets(ym3[1], "") && Math.abs(Number(ym3[1]) - __wantYear) > 1) return true;
        var ym5 = /"@type"\s*:\s*"Movie"[\s\S]{0,2500}?"datePublished"\s*:\s*"((?:19|20)\d{2})(?:-01-01)?"/i.exec(s);
        if (ym5 && ym5[1] && !__yearInTargets(ym5[1], "") && Math.abs(Number(ym5[1]) - __wantYear) > 1) return true;
        var trDateRe = /(?:spec-val|vizyon|yap[\u0131i]m|yay[\u0131i]n|[c\u00e7][\u0131i]k[\u0131i][s\u015f]|release)[^<]{0,25}>?\s*\d{1,2}\s+(?:Ocak|[S\u015e\u015fs]ubat|Mart|Nisan|May[\u0131i]s|Haziran|Temmuz|A[\u011fg]ustos|Eyl[\u00fcu]l|Ekim|Kas[\u0131i]m|Aral[\u0131i]k)\s+((?:19|20)\d{2})\b/gi;
        var trDm, trYMap = {},
            trYList = [];
        while ((trDm = trDateRe.exec(s)) !== null) {
            var trY = Number(trDm[1]);
            if (trY >= 1920 && trY <= 2030 && !trYMap[trDm[1]]) {
                trYMap[trDm[1]] = 1;
                trYList.push(trDm[1]);
            }
        }
        if (trYList.length === 1 && !__yearInTargets(trYList[0], "") && Math.abs(Number(trYList[0]) - __wantYear) > 1) return true;
    } else if (__wantMt === "tv" && __wantYear >= 1900) {
        var isEpUrl = /(?:sezon|bolum|episode|\bs\d{1,2}e\d{1,4}\b)/i.test(cleanPath);
        var ttm = /<title[^>]*>[^<]*?\(\s*((?:19|20)\d{2})(?:\s*[-\u2013]\s*((?:19|20)\d{2}))?\s*\)[^<]*<\/title>/i.exec(s);
        if (ttm && ttm[1]) {
            var ty1 = Number(ttm[1]);
            var ty2 = ttm[2] ? Number(ttm[2]) : 0;
            var inRange = ty2 >= ty1 && __wantYear >= ty1 && __wantYear <= ty2;
            var yrBad = isEpUrl ? (ty1 < __wantYear - 1) : (Math.abs(ty1 - __wantYear) > 1);
            if (!inRange && !__yearInTargets(ttm[1], "") && yrBad) return true;
        }
        if (!isEpUrl) {
            var tld = /"@type"\s*:\s*"TVSeries"[\s\S]{0,600}?(?:"startDate"\s*:\s*"((?:19|20)\d{2})|"datePublished"\s*:\s*"((?:19|20)\d{2})-01-01")/i.exec(s);
            var tldY = tld && (tld[1] || tld[2]);
            if (tldY && !__yearInTargets(tldY, "") && Math.abs(Number(tldY) - __wantYear) > 1) return true;
            var tum = /(?:^|\/)([a-z0-9-]+)-((?:19|20)\d{2})(?:-(?:izle|dizi|dizisi|hd|full|turkce|dublaj|altyazili|online))?(?:\.html)?\/?$/i.exec(cleanU);
            if (tum && tum[2] && !/\d{1,2}-\d{1,2}-(?:19|20)\d{2}$/.test(tum[0]) && !__yearInTargets(tum[2], "") && Math.abs(Number(tum[2]) - __wantYear) > 1) return true;
            var tym2 = /href="[^"]*\/(?:yil|yapim-yili|year)\/((?:19|20)\d{2})\/?"[^>]*rel="tag"/i.exec(s);
            if (tym2 && tym2[1] && !__yearInTargets(tym2[1], "") && Math.abs(Number(tym2[1]) - __wantYear) > 1) return true;
            var tym3 = /(?:yap[\u0131i]m\s*y[\u0131i]l[\u0131i]|yay[\u0131i]n\s*y[\u0131i]l[\u0131i])[^0-9<]{0,25}(?:<[^>]+>\s*){0,3}((?:19|20)\d{2})\b/i.exec(s);
            if (tym3 && tym3[1] && !__yearInTargets(tym3[1], "") && Math.abs(Number(tym3[1]) - __wantYear) > 1) return true;
            var tym4 = /itemprop=["']datePublished["'][^>]*(?:content=["']((?:19|20)\d{2})(?:-01-01)?["']|>\s*((?:19|20)\d{2})\s*<)/i.exec(s);
            var ty4 = tym4 && (tym4[1] || tym4[2]);
            if (ty4 && !__yearInTargets(ty4, "") && Math.abs(Number(ty4) - __wantYear) > 1) return true;
        }
    }
    if (__aliasPool.length > 0 && pageTitle && !hasRightImdb && !/^\/(?:tr|en)\/?$|\/(?:arama|search|kategori|category|tur|genre|yil|year|etiket|tag|sayfa|page|arsiv|archive)\b|-(?:diziler|dizileri|filmler|filmleri)(?:\.php|\.html)?\/?$|\/(?:diziler|filmler|programlar|klasik-diziler|eski-diziler|webtv|tum-diziler|tum-filmler|arsivdeki-diziler)(?:\/(?:arsiv|klasik))?\/?$/i.test(cleanPath) && !/\b(?:arama|search|sonuc|sonuclari|kategori|arsiv|tum\s+bolumler|listesi|404|not\s+found|error|cloudflare|just\s+a\s+moment|attention\s+required|access\s+denied|ddos)\b|baslikli\s+videoyu\s+ok\s+de\s+gorun|video\s+oynaticisi/i.test(__foldMatch(pageTitle))) {
        var genericRe = /\b(?:oynatici|player|players|system|video|embed|watch|stream|hls|cloud|load|play|iframe|file|media|index|home|anasayfa|service|server|document|untitled|loading|redirect|captcha|verify|security|checking|blocked|forbidden|warning|notice|default|welcome|main|portal|cdn|proxy|relay|mirror|source|link|clip|movie|series|episode|online|free|drama|greek|subtitles|tainies|romana|subtitrat|subtitrare|filmeseriale|ok|ru|vk|sibnet|vidmoly|streamtape|filemoon|voe|dood|mixdrop|vidframe|hotstream|behls|phiplayer|fireplayer|smplayer|supervideo|closeload|pilavyer|vidmixi|filesun|primesrc|megaplay|vixcloud|vixsrc|vidsrc|vidfast|openanime|ddizi|dizipal|sinema|net|com|org|tv|web|dl|webrip|bluray|brrip|hdrip|x264|x265|hevc|aac|mp4|mkv|avi|tur|eng|dual|hdfilmcehennemi|fullhdfilmizlesene|filmmodu|dizibox|diziyou|dizilla|sezonlukdizi|jetfilmizle|webfilmizle|kralfilmizle|filmdozu|canlidizi|fullfilmizlede|filmizles|hdcehennemi|filmkafasi|filmcibaba|sinemaizle|filmburada)\b/g;
        var stopRe = /\b(?:the|an|a|of|in|on|at|to|for|and|ve|ile|bir|bu|de|da)\b/g;
        var hostCore = (__foldMatch(cleanU.replace(/^https?:\/\/(?:www\.)?/i, "").split("/")[0].split(".")[0]) || "").replace(/\s+/g, "");
        var ptBase = pageTitle.replace(/\s*(?:\||\u2014|\u00bb|::)\s*.*$/, "").trim();
        var hasNonLatinScript = /[\u0400-\u04FF\u0E00-\u0E7F\u0370-\u03FF\u0600-\u06FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]/.test(ptBase);
        var ptFold = __foldMatch(pageTitle);
        var ptClean = __stripNoise(__foldMatch(ptBase)).replace(genericRe, " ").replace(stopRe, " ").replace(/\s+/g, " ").trim();
        var ptTokens = ptClean ? ptClean.split(" ") : [];
        var namedCount = 0;
        for (var pti = 0; pti < ptTokens.length; pti++) {
            var tk = ptTokens[pti];
            if (hostCore && tk.length >= 4 && (hostCore.indexOf(tk) !== -1 || tk.indexOf(hostCore) !== -1)) continue;
            if (tk.length >= 4 && /[a-z]/.test(tk) && !/^(?:[a-z0-9]{10,})$/.test(tk)) {
                namedCount++;
            }
        }
        var isEmbedPath = /iframe\.php|embed\d*\.php|\/(?:embed-|embed\/|player\/|smplayer\/|vid\/|videoembed\/|watch\/|e\/|v\/|access\/)|\/video\.php|\/play\?/i.test(cleanPath);
        var hasMediaCue = /\b(?:izle|film|filmi|dizi|dizisi|sezon|bolum|b\u00f6l\u00fcm|episode|s\d+e\d+|1080p|720p|dublaj|altyaz|(?:19|20)\d{2}|\.mp4|\.mkv)\b/i.test(pageTitle);
        var isPureNumTitle = /^\s*\d+\s*$/.test(ptBase);
        var shouldCheckTitle = !isPureNumTitle && !(hasNonLatinScript && namedCount === 0) && namedCount > 0 && (isEmbedPath ? hasMediaCue : (__aliasPool.length >= 2 || __hasTrMeta));

        function stripSiteBrand(rawStr) {
            var t = String(rawStr || "").replace(/\s*(?:\||\u2014|\u00bb|::)\s*.*$/, "").replace(/^\s*watch\s+/i, "").replace(/^(.{2,}?\((?:19|20)\d{2}\))\s.*$/, "$1").replace(/[\s._\-\[(]+(?:s\d{1,2}[\s._-]*e\d{1,3}|\d{3,4}p|web[\s._-]?(?:dl|rip)|blu[\s._-]?ray|(?:br|hd|dvd)[\s._-]?rip|[xh][\s._]?26[45])\b.*$/i, "").replace(/\s+(?:episode|ep\.?|b[o\u00f6]l[u\u00fc]m)\s*0*\d+(?:\s*[-\u2013]\s*\d+)?.*$/i, "").replace(/\.(?:mp4|mkv|avi|m3u8|ts)\b.*$/i, "").replace(/\s+[-\u2013]\s+(?:[a-z0-9]+\.(?:com|net|org|tv|cc|biz|to|me|info|live|click|site|online)|(?:hdfilm|fullhd|kral|web|jet|dizibox|diziyou|dizilla|film|dizi|anime|sinema)[a-z0-9\s]{0,22})$/i, "").trim();
            return t;
        }

        function strictMatchesAliases(rawCand) {
            var cleaned = stripSiteBrand(rawCand);
            if (!cleaned) return false;
            if (__tailOk(cleaned, "")) return true;
            var cf = __stripNoise(__foldMatch(cleaned)).replace(genericRe, " ").replace(/\s+/g, " ").trim();
            if (!cf) return false;
            if (__tailOk(cf, "")) return true;
            var cToks = cf.split(" ");
            for (var ai = 0; ai < __aliasPool.length; ai++) {
                var al = __aliasPool[ai];
                if (!al) continue;
                if (cf === al || __numNorm(cf) === __numNorm(al)) return true;
                var alClean = __stripNoise(al);
                if (alClean && (cf === alClean || __numNorm(cf) === __numNorm(alClean))) return true;
                if (al.length >= 5 && cf.indexOf(al) !== -1) {
                    var rem = __stripNoise(cf.replace(al, " ")).replace(genericRe, " ").replace(stopRe, " ").replace(/\s+/g, " ").trim();
                    if (!rem || (hostCore && rem.replace(/\s+/g, "") === hostCore)) return true;
                }
                if (cf.length >= 10 && cToks.length >= 2 && (" " + al + " ").indexOf(" " + cf + " ") !== -1 && !__sequelConflict(cf, al)) return true;
                var aWords = al.split(" ").filter(function(w) {
                    return w.length >= 4 && !/^(?:the|and|for|with|from|into|bir|ile)$/.test(w);
                });
                if (aWords.length >= 2) {
                    var allIn = true;
                    for (var wi = 0; wi < aWords.length; wi++) {
                        if ((" " + cf + " ").indexOf(" " + aWords[wi] + " ") === -1) {
                            allIn = false;
                            break;
                        }
                    }
                    if (allIn && !__sequelConflict(cf, al) && cToks.length <= aWords.length + 2) return true;
                }
            }
            return false;
        }

        function overlapsAliases(candFold) {
            return strictMatchesAliases(candFold);
        }
        if (shouldCheckTitle && !strictMatchesAliases(ptBase) && !(h1Text && strictMatchesAliases(h1Text))) {
            var kwM = /<meta[^>]+name=["']keywords["'][^>]+content=["']([^"']{1,600})["']/i.exec(s);
            var kwOk = false;
            if (kwM && kwM[1]) {
                var kwParts = kwM[1].split(",");
                for (var kpi = 0; kpi < kwParts.length && !kwOk; kpi++) {
                    var kp = kwParts[kpi].trim();
                    if (kp && __tailOk(kp, "")) kwOk = true;
                }
                if (!kwOk) {
                    var kwFold = " " + __foldMatch(kwM[1]) + " ";
                    for (var ki = 0; ki < __aliasPool.length; ki++) {
                        if (__aliasPool[ki] && __aliasPool[ki].length >= 4 && kwFold.indexOf(" " + __aliasPool[ki] + " ") !== -1 && !__sequelConflict(__foldMatch(ptBase), __aliasPool[ki])) {
                            kwOk = true;
                            break;
                        }
                    }
                }
            }
            if (!kwOk) return true;
        }
        var parenM = (__aliasPool.length >= 2 || __hasTrMeta) ? /\(([^()]{4,60})\)/.exec(ptBase) : null;
        if (parenM && parenM[1] && !/^\s*(?:19|20)\d{2}(?:\s*[-\u2013]\s*(?:19|20)\d{2})?\s*$/.test(parenM[1])) {
            var parenFold = __foldMatch(parenM[1]);
            var parenClean = __stripNoise(parenFold).replace(/\b(?:extended|theatrical|director|directors|cut|edition|versiyon|version|surum|surumu|uzatilmis|sansursuz|unrated|uncut|remastered|imax|special|ozel|final)\b/g, " ").replace(genericRe, " ").replace(stopRe, " ").replace(/\s+/g, " ").trim();
            var pToks = parenClean ? parenClean.split(" ") : [];
            var pHasNamed = false;
            for (var pki = 0; pki < pToks.length; pki++) {
                if (pToks[pki].length >= 4 && /[a-z]/.test(pToks[pki])) {
                    pHasNamed = true;
                    break;
                }
            }
            if (pHasNamed && !overlapsAliases(parenFold)) return true;
        }
    }
    return false;
}
if (__origFetch && !__origFetch.__bbWrapped) {
    var __wrapFetch = function(url, opts) {
        var urlStr = String(url && typeof url === "object" && url.url ? url.url : (url || ""));
        var isMeta = __isMetaHost(urlStr);
        if (!isMeta && __embedUrlMismatch(urlStr)) {
            return Promise.resolve({
                ok: false,
                status: 404,
                url: urlStr,
                headers: {
                    get: function() {
                        return null;
                    }
                },
                text: function() {
                    return Promise.resolve("");
                },
                json: function() {
                    return Promise.resolve({});
                }
            });
        }
        return __origFetch(url, opts).then(function(r) {
            if (!isMeta) {
                if (r && (r.ok || r.status === 404)) __attOk = true;
                else if (r && (r.status === 403 || r.status === 429 || r.status === 451 || r.status >= 500) && !__attOk) __attFatal = true;
                var finalUrl = String((r && r.url) || urlStr);
                if (__embedUrlMismatch(finalUrl)) {
                    return {
                        ok: false,
                        status: 404,
                        url: finalUrl,
                        headers: {
                            get: function() {
                                return null;
                            }
                        },
                        text: function() {
                            return Promise.resolve("");
                        },
                        json: function() {
                            return Promise.resolve({});
                        }
                    };
                }
                if (r && r.ok && typeof r.text === "function" && !__isSearchOrAsset(finalUrl)) {
                    try {
                        var origText = r.text;
                        r.text = function() {
                            return origText.call(r).then(function(body) {
                                return __pageMismatch(finalUrl, body) ? "" : body;
                            });
                        };
                    } catch (e) {}
                }
            } else if ((!__wantYear || !__wantRuntimeMin) && r && r.ok && typeof r.text === "function" && new RegExp("^https?:\\/\\/v3-cinemeta\\.strem\\.io\\/meta\\/", "i").test(urlStr)) {
                try {
                    var origMetaText = r.text;
                    r.text = function() {
                        return origMetaText.call(r).then(function(body) {
                            if (body) {
                                if (!__wantYear) {
                                    var cmY = /"(?:releaseInfo|year)"\s*:\s*"?((?:19|20)\d{2})/i.exec(body);
                                    if (cmY && cmY[1]) __wantYear = Number(cmY[1]) || 0;
                                }
                                if (!__wantRuntimeMin) {
                                    var cmR = /"runtime"\s*:\s*"?(\d{1,3})\s*(?:min|dk|m\b)?/i.exec(body);
                                    if (cmR && cmR[1]) __wantRuntimeMin = Number(cmR[1]) || 0;
                                }
                            }
                            return body;
                        });
                    };
                } catch (e) {}
            }
            return r;
        }, function(err) {
            if (!isMeta && !__attOk) __attFatal = true;
            throw err;
        });
    };
    __wrapFetch.__bbWrapped = 1;
    try {
        fetch = __wrapFetch;
    } catch (e) {}
}

function __decodeEnt(s) {
    return String(s || "").replace(/&#x([0-9a-f]+);/gi, function(_, h) {
        return String.fromCharCode(parseInt(h, 16));
    }).replace(/&#(\d+);/g, function(_, d) {
        return String.fromCharCode(parseInt(d, 10));
    }).replace(/&amp;/g, "&").replace(/&quot;/g, "\"").replace(/&apos;|&#0?39;/g, "'").replace(/&nbsp;/g, " ").replace(/&[mn]dash;/g, "-");
}

function __foldMatch(v) {
    return __decodeEnt(v).replace(/\u00bd/g, " 1 5 ").replace(/[\u00e0-\u00e5\u00c0-\u00c5]/g, "a").replace(/[\u00e8-\u00eb\u00c8-\u00cb]/g, "e").replace(/[\u00ec-\u00ef\u00cc-\u00cf]/g, "i").replace(/[\u00f9-\u00fb\u00d9-\u00db]/g, "u").replace(/[\u00f2-\u00f5\u00d2-\u00d5]/g, "o").replace(/[\u00f1\u00d1]/g, "n").replace(/[\u0131\u0130I]/g, "i").replace(/\u0307/g, "").replace(/[\u015f\u015e]/g, "s").replace(/[\u011f\u011e]/g, "g").replace(/[\u00e7\u00c7]/g, "c").replace(/[\u00f6\u00d6]/g, "o").replace(/[\u00fc\u00dc]/g, "u").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
}
var __sequelCueRe = /(?:^|\s)(?:part|bolum|chapter|season|sezon|book|vol|volume|episode|movie|film|ova|special|reloaded|revolutions|resurrections|shippuden|shippuuden|boruto|new\s+blood|original\s+sin|born\s+again|way\s+of\s+water|el\s+camino|no\s+way\s+home|homecoming|far\s+from\s+home|brotherhood|final\s+season|lost\s+girls|no\s+regrets|[2-9]|1\d|ii|iii|iv|v|vi)(?=$|\s)/;
var __enSubCueRe = /(?:^|\s)(?:the|of|and|in|to|for|with|from|into|new|last|way|blood|dead|dark|rise|rises|fall|return|returns|begins|forever|awakens|strikes|legacy|origins|revenge|redemption|retribution|resurrection|reborn|aftermath|chronicles|legend|adventures|world|war|fire|ash|shadow|shadows|secret|final|beyond|king|queen|knight|man|woman|girl|boy|city|house|night|day|movie)(?=$|\s)/;

function __sequelConflict(candFold, aliasFold) {
    var cf = __numNorm(String(candFold || ""));
    var af = __numNorm(String(aliasFold || ""));
    var cNums = cf.match(/(?:^|\s)([2-9]|1\d)(?=$|\s)/g) || [];
    var aNums = af.match(/(?:^|\s)([2-9]|1\d)(?=$|\s)/g) || [];
    if (cNums.length !== aNums.length) return true;
    for (var i = 0; i < cNums.length; i++) {
        if (cNums[i].trim() !== aNums[i].trim()) return true;
    }
    var cues = ["shippuden", "shippuuden", "boruto", "reloaded", "revolutions", "resurrections", "new blood", "original sin", "born again", "way of water", "el camino", "no way home", "homecoming", "far from home", "brotherhood", "movie"];
    for (var j = 0; j < cues.length; j++) {
        var cue = cues[j];
        var inC = (" " + cf + " ").indexOf(" " + cue + " ") !== -1;
        var inA = (" " + af + " ").indexOf(" " + cue + " ") !== -1;
        if (inC !== inA) return true;
    }
    return false;
}

function __safeAlt(altItem, primaries, hasLatinPrimary) {
    var s = String(altItem || "").trim();
    if (!s) return false;
    var af = __foldMatch(s);
    if (af.length < 4) return false;
    if (hasLatinPrimary && !/[A-Za-z0-9]/.test(s)) return false;
    var pJoined = " " + primaries.map(__foldMatch).join(" ") + " ";
    if (/\b(?:season\s+[2-9]|no\s+regrets|lost\s+girls|final\s+season|ova)\b/i.test(af) && !/\b(?:season\s+[2-9]|no\s+regrets|lost\s+girls|final\s+season|ova)\b/i.test(pJoined)) {
        return false;
    }
    if (hasLatinPrimary) {
        var aWords = af.split(" ");
        var shared = false;
        for (var wi = 0; wi < aWords.length; wi++) {
            var w = aWords[wi];
            if (w.length >= 3 && !/^(?:the|and|for|with|from|movie|film|part|chapter)$/.test(w) && pJoined.indexOf(" " + w + " ") !== -1) {
                shared = true;
                break;
            }
        }
        if (!shared) return false;
    }
    return true;
}

function __numNorm(s) {
    return String(s || "").replace(/\b(?:bolum|part)\s+(?:iki|two|ii)\b/g, "2").replace(/\b(?:bolum|part)\s+(?:uc|three|iii)\b/g, "3").replace(/\b(?:bolum|part)\s+(?:dort|four|iv)\b/g, "4").replace(/\b(?:bolum|part)\s+(?:bes|five|v)\b/g, "5").replace(/\b(?:bolum|part)\s+(\d+)\b/g, "$1").replace(/\s+(?:iki|two|ii)$/g, " 2").replace(/\s+(?:uc|three|iii)$/g, " 3").replace(/\s+(?:dort|four|iv)$/g, " 4").replace(/\s+(?:bes|five|v)$/g, " 5");
}

function __stripNoise(s) {
    return String(s || "").replace(/\b(?:\d+(?:st|nd|rd|th)?\s+season|season\s+\d+|\d+\s+sezon|sezon\s+\d+|cour\s+\d+|bolum\s+\d+|\d+\s+bolum|s\d+e\d+)\b/g, " ").replace(/\b(?:19|20)\d{2}\b/g, " ").replace(/\b(?:izle|full|hd\d*|hdizle|fullhd|1080p|720p|480p|4k|uhd|turkce|dublaj|altyazili|altyazi|dual|film|filmi|dizi|dizisi|yerli|yabanci|online|bedava|tek|parca|orijinal|tr|en|sub|dub|sinema|son|bolum|bolumler|tum|kore|cin|tayvan|tayland|japon|japonya|asya|hint|iran|sezon|season|anime|cizgi)\b/g, " ").replace(/\s+/g, " ").trim();
}

function __addAlias(v) {
    var f = __foldMatch(v);
    if (!f) return;
    if (__aliasPool.indexOf(f) === -1) __aliasPool.push(f);
    var core = f.replace(/^(?:the|an|a)\s+/, "");
    if (core && core !== f && (core.length >= 6 || core.indexOf(" ") !== -1) && __aliasPool.indexOf(core) === -1) __aliasPool.push(core);
}

function __setAliases(list) {
    __aliasPool = [];
    for (var i = 0; i < (list || []).length; i++) __addAlias(list[i]);
}

function __matchSingle(hn, hClean, hNum, hCleanNum, t) {
    if (!t) return false;
    var tn = __numNorm(t);
    if (hn === t || hClean === t || hNum === tn || hCleanNum === tn) return true;
    if (t.length >= 6) {
        var tc = t.replace(/\s+/g, "");
        if (hn.replace(/\s+/g, "") === tc || hClean.replace(/\s+/g, "") === tc) return true;
    }
    var tCore = t.replace(/^the\s+/, "");
    if (hn.indexOf(t + " ") === 0) {
        var r1 = __stripNoise(hn.slice(t.length + 1));
        if (!r1 || (tCore.length >= 4 && (r1 === t || r1 === tCore)) || (r1 === "1" && !/\d$/.test(t))) return true;
    }
    if (tn !== t && hNum.indexOf(tn + " ") === 0) {
        var r2 = __stripNoise(hNum.slice(tn.length + 1));
        if (!r2 || (tCore.length >= 4 && (r2 === tn || r2 === tCore)) || (r2 === "1" && !/\d$/.test(tn))) return true;
    }
    return false;
}

function __yearInTargets(y, wn) {
    var re = new RegExp("(?:^|[^0-9])" + y + "(?=$|[^0-9])");
    if (wn && re.test(wn)) return true;
    for (var i = 0; i < __aliasPool.length; i++) {
        if (__aliasPool[i] && re.test(__aliasPool[i])) return true;
    }
    return false;
}

function __yearConflict(rawStr, wn) {
    if (!__wantYear || __wantYear < 1900) return false;
    var s = String(rawStr || "");
    if (__wantMt === "movie") {
        var re = /(?:^|[^0-9])((?:19|20)\d{2})(?=$|[^0-9])/g,
            m;
        while ((m = re.exec(s)) !== null) {
            var y = Number(m[1]);
            if (y < 1915 || y > 2035) continue;
            if (__yearInTargets(m[1], wn)) continue;
            if (Math.abs(y - __wantYear) > 1) return true;
        }
        return false;
    }
    if (__wantMt === "tv") {
        var tre = /\(\s*((?:19|20)\d{2})(?:\s*[-\u2013]\s*((?:19|20)\d{2}))?\s*\)/g,
            tm;
        while ((tm = tre.exec(s)) !== null) {
            var y1 = Number(tm[1]);
            var y2 = tm[2] ? Number(tm[2]) : 0;
            if (y1 < 1915 || y1 > 2035) continue;
            if (y2 >= y1 && __wantYear >= y1 && __wantYear <= y2) continue;
            if (__yearInTargets(tm[1], wn)) continue;
            if (Math.abs(y1 - __wantYear) > 1) return true;
        }
    }
    return false;
}

function __tailOk(h, w) {
    var hn = __foldMatch(h),
        wn = __foldMatch(w);
    if (!hn) return false;
    if (__yearConflict(h, wn)) return false;
    var targets = [],
        seen = {};
    if (wn) {
        seen[wn] = 1;
        targets.push(wn);
        var wCore = wn.replace(/^(?:the|an|a)\s+/, "");
        if (wCore && wCore !== wn && (wCore.length >= 6 || wCore.indexOf(" ") !== -1) && !seen[wCore]) {
            seen[wCore] = 1;
            targets.push(wCore);
        }
    }
    for (var ai = 0; ai < __aliasPool.length; ai++) {
        if (__aliasPool[ai] && !seen[__aliasPool[ai]]) {
            seen[__aliasPool[ai]] = 1;
            targets.push(__aliasPool[ai]);
        }
    }
    if (!targets.length) return false;
    var hClean = __stripNoise(hn),
        hNum = __numNorm(hn),
        hCleanNum = __numNorm(hClean);
    for (var ti = 0; ti < targets.length; ti++) {
        if (__matchSingle(hn, hClean, hNum, hCleanNum, targets[ti])) return true;
    }
    var rawParts = String(h || "").split(/\s+[-\u2013\u2014/|]\s+|[()]/);
    if (rawParts.length > 1) {
        var cleanParts = [];
        for (var rpi = 0; rpi < rawParts.length; rpi++) {
            var rpn = __foldMatch(rawParts[rpi]);
            var rpc = __stripNoise(rpn);
            cleanParts.push({
                raw: rawParts[rpi],
                pn: rpn,
                pClean: rpc,
                pNum: __numNorm(rpn),
                pCleanNum: __numNorm(rpc)
            });
        }
        var p0Clean = cleanParts[0] ? cleanParts[0].pClean : "";

        function partMatchesAny(cp) {
            if (!cp || !cp.pn || /^(?:19|20)\d{2}$/.test(cp.pn)) return false;
            for (var txi = 0; txi < targets.length; txi++) {
                if (__matchSingle(cp.pn, cp.pClean, cp.pNum, cp.pCleanNum, targets[txi])) return true;
            }
            return false;
        }
        for (var pi = 0; pi < cleanParts.length; pi++) {
            var cp = cleanParts[pi];
            if (!cp.pn || /^(?:19|20)\d{2}$/.test(cp.pn)) continue;
            if (pi > 0 && p0Clean && cp.pClean.indexOf(" ") === -1 && cp.pClean.length < 8) continue;
            if (!partMatchesAny(cp)) continue;
            var otherBad = false;
            for (var oi = 0; oi < cleanParts.length; oi++) {
                if (oi === pi) continue;
                var oc = cleanParts[oi];
                if (!oc.pClean || /^(?:19|20)\d{2}$/.test(oc.pn)) continue;
                if (partMatchesAny(oc)) continue;
                if (__sequelCueRe.test(oc.pClean) || __sequelCueRe.test(oc.pCleanNum)) {
                    otherBad = true;
                    break;
                }
                if (oc.pClean.indexOf(" ") !== -1 && __enSubCueRe.test(oc.pClean)) {
                    otherBad = true;
                    break;
                }
            }
            if (!otherBad) return true;
        }
    }
    if (targets.length >= 2) {
        for (var i = 0; i < targets.length; i++) {
            var a = targets[i],
                an = __numNorm(a);
            for (var j = 0; j < targets.length; j++) {
                if (i === j) continue;
                var b = targets[j],
                    bn = __numNorm(b);
                if (a === b) continue;
                if (hClean === a + " " + b || hCleanNum === an + " " + bn) return true;
                if (hClean.indexOf(a + " ") === 0) {
                    var tail = hClean.slice(a.length + 1).trim();
                    if (tail === b || __numNorm(tail) === bn) return true;
                }
            }
        }
    }
    return false;
}

function __queryVariants(list) {
    var out = [],
        seen = {};

    function add(v) {
        var clean = String(v || "").replace(/\s*\(\d{4}[^)]*\)\s*$/, "").trim();
        var k = clean.toLowerCase().replace(/\s+/g, " ");
        if (!clean || !k || seen[k]) return;
        seen[k] = 1;
        out.push(clean);
    }

    function addClean(v) {
        var s = String(v || "").replace(/\s*\(\d{4}[^)]*\)\s*$/, "").trim();
        if (!s) return;
        var sm = /^([^:]+):.*?\b(?:part|bolum|b\u00f6l\u00fcm)\s+(?:(two|iki|ii|2)|(three|uc|\u00fc\u00e7|iii|3)|(four|dort|d\u00f6rt|iv|4))\b/i.exec(s);
        if (sm) {
            var n = sm[2] ? "2" : sm[3] ? "3" : sm[4] ? "4" : "";
            if (n) add(sm[1].trim() + " " + n);
        }
        var p1 = /^([^:\u2013\u2014-]+?)\s+[-\u2013\u2014]\s+(?:b[o\u00f6]l[u\u00fc]m|part)\s+1\s*[:\u2013\u2014-]\s*(.+)$/i.exec(s);
        if (p1) {
            add(p1[1].trim() + ": " + p1[2].trim());
            add(p1[1].trim());
        }
        var depunct = s.replace(/[:\u2013\u2014/]+/g, " ").replace(/\s+-\s+/g, " ").replace(/\s+/g, " ").trim();
        if (depunct && depunct !== s) add(depunct);
    }
    for (var i = 0; i < (list || []).length; i++) add(list[i]);
    for (var j = 0; j < (list || []).length; j++) addClean(list[j]);
    return out;
}

function __scopeNorm(v) {
    return __foldMatch(v);
}

function __parseRuntimeMin(v) {
    if (v == null) return 0;
    if (typeof v === "number") return v > 0 ? Math.round(v) : 0;
    var s = String(v || "").trim().toLowerCase();
    if (!s) return 0;
    if (/^\d+$/.test(s)) return parseInt(s, 10) || 0;
    var hm = /(\d+)\s*h/.exec(s);
    var mm = /(\d+)\s*m/.exec(s);
    var mins = (hm ? parseInt(hm[1], 10) * 60 : 0) + (mm ? parseInt(mm[1], 10) : 0);
    if (mins > 0) return mins;
    var n = /(\d+)/.exec(s);
    return n ? (parseInt(n[1], 10) || 0) : 0;
}

function __metaIsTr(meta) {
    if (!meta) return false;
    var lang = __scopeNorm(meta.lang || "");
    if (lang === "tr") return true;
    var cs = meta.countries || [];
    for (var i = 0; i < cs.length; i++) {
        if (/^(?:tr|turkey|turkiye)$/.test(__scopeNorm(cs[i]))) return true;
    }
    return false;
}

function __scopeAllow(scope, meta) {
    if (!scope || !meta) return true;
    var gs = meta.genres || [];
    var cs = meta.countries || [];
    var lang = __scopeNorm(meta.lang || "");
    var i, g, c;
    if (scope === "anime") {
        if (!gs.length) return true;
        for (i = 0; i < gs.length; i++) {
            g = __scopeNorm(gs[i]);
            if (/^(?:16|animation|animasyon)$/.test(g)) return true;
        }
        return false;
    }
    if (scope === "kids") {
        if (!gs.length) return true;
        for (i = 0; i < gs.length; i++) {
            g = __scopeNorm(gs[i]);
            if (/^(?:16|10751|10762|animation|animasyon|family|aile|kids|cocuk)$/.test(g)) return true;
        }
        return false;
    }
    if (scope === "doc") {
        if (!gs.length) return true;
        for (i = 0; i < gs.length; i++) {
            g = __scopeNorm(gs[i]);
            if (/^(?:99|documentary|belgesel)$/.test(g)) return true;
        }
        return false;
    }
    if (scope === "tr") {
        if (!cs.length && !lang) return true;
        return __metaIsTr(meta);
    }
    if (scope === "asian") {
        if (!cs.length && !lang) return true;
        if (lang && /^(?:ko|ja|zh|th|hi|ta|te|ml|tl|id|vi|ms|cn)$/.test(lang)) return true;
        for (i = 0; i < cs.length; i++) {
            c = __scopeNorm(cs[i]);
            if (/^(?:kr|jp|cn|tw|th|hk|in|ph|id|my|vn|sg|pk|south korea|korea|japan|china|taiwan|thailand|hong kong|india|philippines|indonesia|malaysia|vietnam|singapore|pakistan|guney kore|kore|japonya|cin|tayvan|tayland|hindistan)$/.test(c)) return true;
        }
        return false;
    }
    if (scope === "short") {
        if (!meta.runtimeMin || meta.runtimeMin <= 0) return false;
        return meta.runtimeMin <= 15;
    }
    return true;
}

function __bbResolve(raw, mediaType) {
    var kind = mediaType === "movie" ? "movie" : "series";
    var id = String(raw || "").trim();
    if (!id) return Promise.resolve(null);
    return fetch("https://katalog.bigbullapp.com/resolve/" + kind + "/" + encodeURIComponent(id) + ".json", {
        headers: {
            ["User-Agent"]: "BigBullNuvio/1.0",
            ["Accept"]: "application/json"
        }
    }).then(function(r) {
        return r.ok ? r.json() : null;
    }).then(function(j) {
        if (!j || typeof j !== "object" || (!j.imdb && !j.tr && !j.en && !j.orig)) return null;
        return {
            imdb: /^tt\d+$/.test(String(j.imdb || "")) ? String(j.imdb) : "",
            tmdb: /^\d+$/.test(String(j.tmdb || "")) ? String(j.tmdb) : "",
            tr: String(j.tr || "").trim(),
            en: String(j.en || "").trim(),
            orig: String(j.orig || "").trim(),
            alts: Array.isArray(j.alts) ? j.alts.filter(Boolean) : [],
            year: parseInt(String(j.year || 0), 10) || 0,
            runtimeMin: parseInt(String(j.runtimeMin || 0), 10) || 0,
            lang: String(j.lang || "").trim(),
            countries: Array.isArray(j.countries) ? j.countries.filter(Boolean) : [],
            genres: Array.isArray(j.genres) ? j.genres.filter(Boolean) : []
        };
    }).catch(function() {
        return null;
    });
}

function __elfMeta(id, mediaType, lang) {
    var kind = mediaType === "movie" ? "movie" : "series";
    var key = /^\d+$/.test(String(id || "")) ? ("tmdb:" + id) : String(id || "");
    if (!key) return Promise.resolve({
        imdb: "",
        name: "",
        year: 0,
        runtimeMin: 0,
        countries: [],
        genres: []
    });
    var base = lang === "tr" ? "https://tmdb.elfhosted.com/%7B%22language%22%3A%22tr-TR%22%7D" : "https://tmdb.elfhosted.com";
    return fetch(base + "/meta/" + kind + "/" + encodeURIComponent(key) + ".json", {
        headers: {
            ["User-Agent"]: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            ["Accept"]: "application/json"
        }
    }).then(function(r) {
        return r.ok ? r.json() : null;
    }).then(function(j) {
        var m = (j && j.meta) || {};
        var imdb = /^tt\d+$/.test(String(m.imdb_id || "")) ? String(m.imdb_id) : "";
        var name = String(m.name || "").replace(/\s*\(\d{4}[^)]*\)\s*$/, "").trim();
        var year = parseInt(String(m.year || m.releaseInfo || "").slice(0, 4), 10) || 0;
        var runtimeMin = __parseRuntimeMin(m.runtime);
        var countries = String(m.country || "").split(/[,/]/).map(function(x) {
            return x.trim();
        }).filter(Boolean);
        var genres = Array.isArray(m.genres) ? m.genres.map(function(x) {
            return String(x || "").trim();
        }).filter(Boolean) : [];
        return {
            imdb: imdb,
            name: name,
            year: year,
            runtimeMin: runtimeMin,
            countries: countries,
            genres: genres
        };
    }).catch(function() {
        return {
            imdb: "",
            name: "",
            year: 0,
            runtimeMin: 0,
            countries: [],
            genres: []
        };
    });
}

function __wdEntity(raw, mediaType) {
    var api = "https://www.wikidata.org/w/api.php?format=json";
    var wdHeaders = {
        ["User-Agent"]: "BigBullNuvio/1.0 (https://github.com/F0Rextasy/bigbullapp-cs)",
        ["Accept"]: "application/json"
    };
    var stmt = /^tt\d+$/.test(raw) ? "P345=" + raw : (mediaType === "movie" ? "P4947=" : "P4983=") + raw;
    return fetch(api + "&action=query&list=search&srlimit=1&srsearch=" + encodeURIComponent("haswbstatement:" + stmt), {
        headers: wdHeaders
    }).then(function(r) {
        return r.ok ? r.json() : null;
    }).then(function(j) {
        var hits = (j && j.query && j.query.search) || [];
        if (!hits.length) return null;
        return fetch(api + "&action=wbgetentities&props=claims|labels|aliases&languages=tr|en&ids=" + hits[0].title, {
            headers: wdHeaders
        }).then(function(r) {
            return r.ok ? r.json() : null;
        });
    }).then(function(j) {
        var ents = (j && j.entities) || {},
            k, c, rows, i, imdb = "",
            titles = [],
            l, a;
        for (k in ents) {
            c = ents[k].claims || {};
            rows = c.P345 || [];
            for (i = 0; i < rows.length && !imdb; i++) {
                var v = rows[i] && rows[i].mainsnak && rows[i].mainsnak.datavalue && rows[i].mainsnak.datavalue.value;
                if (/^tt\d+$/.test(String(v || ""))) imdb = String(v);
            }
            l = ents[k].labels || {};
            a = ents[k].aliases || {};
            if (l.tr && l.tr.value) titles.push(l.tr.value);
            if (l.en && l.en.value) titles.push(l.en.value);
            for (i = 0; i < (a.tr || []).length && i < 2; i++) titles.push(a.tr[i].value);
        }
        return {
            imdb: imdb,
            titles: titles
        };
    }).catch(function() {
        return {
            imdb: "",
            titles: []
        };
    });
}
var __origGetStreams = module.exports.getStreams;
module.exports.getStreams = function(id, mediaType, season, episode) {
    var raw = String(id || "");
    var mt = mediaType === "series" ? "tv" : mediaType;
    if (typeof __types !== "undefined" && __types && __types.length && __types.indexOf(mt) === -1) {
        return Promise.resolve([]);
    }
    if (!/^\d+$/.test(raw)) {
        if (!/^__alt__:/.test(raw)) {
            var sameReq = (__wantImdb && __wantImdb === raw && __wantMt === mt);
            __tmdbId = "";
            __wantImdb = /^tt\d+$/.test(raw) ? raw : "";
            if (!sameReq) {
                __wantYear = 0;
                __wantRuntimeMin = 0;
                __wantIsTr = false;
                __aliasPool = [];
                __wantAbsEp = 0;
            }
            __wantMt = mt;
            __wantSeason = parseInt(season, 10) || 0;
            __wantEp = parseInt(episode, 10) || 0;
            __attOk = false;
            __attFatal = false;
            __stopRetry = false;
        } else {
            var am = /\|(\d+)$/.exec(raw);
            if (am) __wantAbsEp = parseInt(am[1], 10) || __wantAbsEp;
            try {
                __addAlias(decodeURIComponent(raw.slice(8).split("|")[0]));
            } catch (e) {}
        }
        try {
            return Promise.resolve(__origGetStreams(raw, mt, season, episode)).catch(function() {
                return [];
            });
        } catch (e) {
            return Promise.resolve([]);
        }
    }
    __tmdbId = raw;
    __wantImdb = "";
    __wantYear = 0;
    __wantRuntimeMin = 0;
    __wantIsTr = false;
    __wantMt = mt;
    __wantSeason = parseInt(season, 10) || 0;
    __wantEp = parseInt(episode, 10) || 0;
    __wantAbsEp = 0;
    __aliasPool = [];
    __attOk = false;
    __attFatal = false;
    __stopRetry = false;
    var usedAttempts = 0;
    var tv = mt !== "movie";
    var headers = {
        ["User-Agent"]: "BigBullNuvio/1.0 (https://github.com/F0Rextasy/bigbullapp-cs)",
        ["Accept"]: "application/json"
    };
    var key = typeof TMDB_API_KEY !== "undefined" ? TMDB_API_KEY : "";

    function fromTmdbRich() {
        if (!key) return Promise.resolve(null);
        var url = "https://api.themoviedb.org/3/" + (tv ? "tv" : "movie") + "/" + raw + "?api_key=" + encodeURIComponent(key) + "&language=tr-TR&append_to_response=external_ids,alternative_titles";
        return fetch(url, {
            headers: headers
        }).then(function(r) {
            return r.ok ? r.json() : null;
        }).then(function(j) {
            if (!j) return null;
            var imdb = String(((j.external_ids && j.external_ids.imdb_id) || j.imdb_id) || "");
            var tr = String(j.title || j.name || "").trim();
            var orig = String(j.original_title || j.original_name || "").trim();
            var alts = [];
            var rawAlts = (j.alternative_titles && (j.alternative_titles.titles || j.alternative_titles.results)) || [];
            for (var i = 0; i < rawAlts.length && alts.length < 4; i++) {
                var a = rawAlts[i] || {};
                if ((a.iso_3166_1 === "TR" || a.iso_3166_1 === "US" || a.iso_3166_1 === "GB") && a.title) alts.push(String(a.title).trim());
            }
            var countries = [];
            if (Array.isArray(j.origin_country))
                for (i = 0; i < j.origin_country.length; i++)
                    if (j.origin_country[i]) countries.push(String(j.origin_country[i]).trim());
            if (Array.isArray(j.production_countries)) {
                for (i = 0; i < j.production_countries.length; i++) {
                    var pc = j.production_countries[i] || {};
                    if (pc.iso_3166_1) countries.push(String(pc.iso_3166_1).trim());
                    if (pc.name) countries.push(String(pc.name).trim());
                }
            }
            var genres = [];
            if (Array.isArray(j.genres)) {
                for (i = 0; i < j.genres.length; i++) {
                    var g = j.genres[i] || {};
                    if (g.id != null) genres.push(String(g.id));
                    if (g.name) genres.push(String(g.name).trim());
                }
            }
            var rawRun = Array.isArray(j.episode_run_time) && j.episode_run_time.length ? j.episode_run_time[0] : ((j.last_episode_to_air && j.last_episode_to_air.runtime) || j.runtime || 0);
            return {
                imdb: /^tt\d+$/.test(imdb) ? imdb : "",
                tr: tr,
                orig: orig,
                alts: alts,
                year: parseInt(String(j.release_date || j.first_air_date || "").slice(0, 4), 10) || 0,
                runtimeMin: __parseRuntimeMin(rawRun),
                lang: String(j.original_language || "").trim(),
                countries: countries,
                genres: genres
            };
        }).catch(function() {
            return null;
        });
    }

    function callAlt(t, absEp) {
        if (__stopRetry || (__attFatal && !__attOk)) return Promise.resolve([]);
        var arg = "__alt__:" + encodeURIComponent(t) + (absEp ? ("|" + absEp) : "");
        try {
            return Promise.resolve(__origGetStreams(arg, mt, season, episode)).catch(function() {
                return [];
            });
        } catch (e) {
            return Promise.resolve([]);
        }
    }

    function tryTitles(list, tried, absEp, limit) {
        var cap = limit || 3;
        var cands = __queryVariants(list);
        var chain = Promise.resolve([]);
        for (var i = 0; i < cands.length && usedAttempts < cap; i++) {
            (function(cand) {
                var lk = cand.toLowerCase().replace(/\s+/g, " ");
                if (!cand || !lk || tried[lk]) return;
                tried[lk] = 1;
                usedAttempts++;
                chain = chain.then(function(out) {
                    if (out && out.length) return out;
                    if (__stopRetry || (__attFatal && !__attOk)) return [];
                    return callAlt(cand, absEp);
                });
            })(cands[i]);
        }
        return chain;
    }
    return fromTmdbRich().then(function(rich) {
        if (rich && (rich.tr || rich.orig || rich.imdb)) {
            return [rich, null, null, true];
        }
        return __bbResolve(raw, mt).then(function(bb) {
            if (bb && (bb.tr || bb.en || bb.orig || bb.imdb)) {
                return [bb, null, null, true];
            }
            return __elfMeta(raw, mt, "en").then(function(elfEn) {
                if (tv && !(elfEn && (elfEn.imdb || elfEn.name)) && (parseInt(season, 10) || 1) === 1 && (parseInt(episode, 10) || 1) === 1 && typeof __types !== "undefined" && __types && __types.indexOf("movie") !== -1) {
                    return __bbResolve(raw, "movie").then(function(bbMov) {
                        if (bbMov && (bbMov.tr || bbMov.en || bbMov.orig || bbMov.imdb)) {
                            mt = "movie";
                            tv = false;
                            __wantMt = "movie";
                            return [bbMov, null, null, true];
                        }
                        return [null, null, elfEn, false];
                    });
                }
                return [null, null, elfEn, false];
            });
        });
    }).then(function(res) {
        var rich = res[0];
        var elfEn = res[2] || {
            imdb: "",
            name: "",
            year: 0,
            runtimeMin: 0,
            countries: [],
            genres: []
        };
        var trFetched = !!res[3];
        var metaInfo = {
            lang: (rich && rich.lang) || "",
            runtimeMin: (rich && rich.runtimeMin) || elfEn.runtimeMin || 0,
            countries: ((rich && rich.countries) || []).concat(elfEn.countries || []),
            genres: ((rich && rich.genres) || []).concat(elfEn.genres || [])
        };
        if (typeof __scope !== "undefined" && __scope && !__scopeAllow(__scope, metaInfo)) {
            return [];
        }
        var trP = (!rich && __metaIsTr(metaInfo)) ? __elfMeta(raw, mt, "tr").then(function(et) {
            trFetched = true;
            return et;
        }) : Promise.resolve(null);
        return trP.then(function(elfTr) {
            elfTr = elfTr || {
                imdb: "",
                name: "",
                year: 0,
                countries: [],
                genres: []
            };
            var imdb = (rich && rich.imdb) || elfTr.imdb || elfEn.imdb || "";
            __wantImdb = imdb;
            __wantYear = (rich && rich.year) || elfTr.year || elfEn.year || 0;
            __wantRuntimeMin = Number(metaInfo.runtimeMin) || 0;
            __wantIsTr = !!__metaIsTr(metaInfo);
            __wantLang = String(metaInfo.lang || "").toLowerCase();
            if (rich || trFetched) __hasTrMeta = true;
            var trTitle = (rich && rich.tr) || elfTr.name || "";
            var enTitle = (rich && rich.en) || elfEn.name || (rich && rich.orig) || "";
            __wantTitle = (__wantIsTr ? (trTitle || (rich && rich.orig) || enTitle) : (enTitle || trTitle || (rich && rich.orig) || "")).trim();
            var aliases = [];
            if (trTitle) aliases.push(trTitle);
            if (enTitle) aliases.push(enTitle);
            if (rich && rich.orig) aliases.push(rich.orig);

            function isLatin(s) {
                return /[A-Za-z0-9]/.test(String(s || ""));
            }
            var hasLatinPrimary = isLatin(trTitle) || isLatin(enTitle) || isLatin(rich && rich.orig);
            var primaries = [trTitle, enTitle, (rich && rich.orig) || ""].filter(Boolean);
            var latinAlts = [];
            if (rich && rich.alts) {
                for (var ai = 0; ai < rich.alts.length; ai++) {
                    var altItem = String(rich.alts[ai] || "").trim();
                    if (!__safeAlt(altItem, primaries, hasLatinPrimary)) continue;
                    aliases.push(altItem);
                    if (isLatin(altItem)) latinAlts.push(altItem);
                }
            }
            __setAliases(aliases);
            var searchList = [];
            if (__metaIsTr(metaInfo)) {
                if (trTitle) searchList.push(trTitle);
                for (var lai = 0; lai < latinAlts.length; lai++) searchList.push(latinAlts[lai]);
                if (enTitle) searchList.push(enTitle);
                if (rich && rich.orig && isLatin(rich.orig)) searchList.push(rich.orig);
            } else {
                if (rich && rich.en && isLatin(rich.en)) searchList.push(rich.en);
                if (rich && rich.orig && isLatin(rich.orig)) searchList.push(rich.orig);
                if (elfEn.name && isLatin(elfEn.name)) searchList.push(elfEn.name);
                if (trTitle && isLatin(trTitle)) searchList.push(trTitle);
                for (var laj = 0; laj < latinAlts.length; laj++) searchList.push(latinAlts[laj]);
            }
            if (!searchList.length && trTitle) searchList.push(trTitle);
            if (!searchList.length && rich && rich.orig) searchList.push(rich.orig);
            var tried = {};
            var wantImdbFirst = (typeof __preferImdb === "undefined" || __preferImdb) && imdb;
            if (wantImdbFirst && enTitle && isLatin(enTitle)) {
                tried[enTitle.toLowerCase().replace(/\s+/g, " ")] = 1;
            }
            var initCap = 2;
            var resolvedAbsEp = 0;
            var firstTry;
            if (wantImdbFirst || (!searchList.length && imdb)) {
                try {
                    firstTry = Promise.resolve(__origGetStreams(imdb, mt, season, episode)).catch(function() {
                        return [];
                    });
                } catch (e) {
                    firstTry = Promise.resolve([]);
                }
            } else if (searchList.length) {
                firstTry = tryTitles(searchList, tried, 0, initCap);
            } else {
                firstTry = Promise.resolve([]);
            }
            return firstTry.then(function(streams) {
                if (streams && streams.length) return streams;
                if (__stopRetry || (__attFatal && !__attOk)) return [];
                var absP = (wantImdbFirst && tv && typeof metaOf === "function") ? Promise.resolve(metaOf(imdb, mt, parseInt(season, 10) || 1, parseInt(episode, 10) || 1)).then(function(info) {
                    return (info && info.absEp) || 0;
                }).catch(function() {
                    return 0;
                }) : Promise.resolve(0);
                return absP.then(function(absEp) {
                    resolvedAbsEp = absEp;
                    if (absEp) __wantAbsEp = absEp;
                    return tryTitles(searchList, tried, absEp, initCap);
                });
            }).then(function(streams) {
                if (streams && streams.length) return streams;
                if (__stopRetry || (__attFatal && !__attOk) || trFetched || usedAttempts >= 3) return [];
                return __elfMeta(raw, mt, "tr").then(function(elfTr2) {
                    if (elfTr2 && elfTr2.imdb && !imdb) imdb = elfTr2.imdb;
                    var trN = (elfTr2 && elfTr2.name) || "";
                    if (!trN) return [];
                    aliases.push(trN);
                    __setAliases(aliases);
                    return tryTitles([trN], tried, resolvedAbsEp, 3);
                });
            }).then(function(streams) {
                if (streams && streams.length) return streams;
                if (__stopRetry || (__attFatal && !__attOk) || imdb || aliases.length) return [];
                return __wdEntity(raw, mt).then(function(wd) {
                    if (!wd) return [];
                    __setAliases(wd.titles || []);
                    var pImdb = (wd.imdb && wd.imdb !== imdb && wantImdbFirst) ? Promise.resolve(__origGetStreams(wd.imdb, mt, season, episode)).catch(function() {
                        return [];
                    }) : Promise.resolve([]);
                    return pImdb.then(function(s2) {
                        if (s2 && s2.length) return s2;
                        if (__stopRetry || (__attFatal && !__attOk)) return [];
                        return tryTitles(wd.titles || [], tried, 0);
                    });
                });
            });
        });
    }).catch(function() {
        return [];
    });
};

function __imdbTitle(imdbId, headers) {
    if (!/^tt\d+$/.test(imdbId)) return Promise.resolve("");
    return fetch("https://v3.sg.media-imdb.com/suggestion/t/" + imdbId + ".json", {
        headers: headers
    }).then(function(r) {
        return r.ok ? r.json() : null;
    }).then(function(j) {
        var list = (j && j.d) || [];
        for (var ii = 0; ii < list.length; ii++) {
            if (list[ii] && list[ii].id === imdbId && list[ii].l) {
                if (!__wantYear && Number(list[ii].y) >= 1900) __wantYear = Number(list[ii].y);
                return String(list[ii].l);
            }
        }
        return "";
    }).catch(function() {
        return "";
    });
}

function __altTitles(raw, mediaType, opts) {
    var h = {
        ["User-Agent"]: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        ["Accept"]: "application/json"
    };
    var trP = __elfMeta(raw, mediaType, "tr").then(function(m) {
        if (!__wantYear && m.year >= 1900) __wantYear = m.year;
        if (!__wantRuntimeMin && m.runtimeMin > 0) __wantRuntimeMin = m.runtimeMin;
        return m.name ? [m.name] : [];
    });
    var enP = __elfMeta(raw, mediaType, "en").then(function(m) {
        if (!__wantYear && m.year >= 1900) __wantYear = m.year;
        if (!__wantRuntimeMin && m.runtimeMin > 0) __wantRuntimeMin = m.runtimeMin;
        return m.name ? [m.name] : [];
    });
    var imdb = (opts && opts.preImdb !== undefined) ? Promise.resolve(opts.preImdb ? [opts.preImdb] : []) : __imdbTitle(raw, h).then(function(t) {
        return t ? [t] : [];
    });
    var tvm = /^tt\d+$/.test(raw) && mediaType !== "movie" ? fetch("https://api.tvmaze.com/lookup/shows?imdb=" + raw, {
        headers: h
    }).then(function(r) {
        return r.ok ? r.json() : null;
    }).then(function(j) {
        return (j && j.name) ? [j.name] : [];
    }).catch(function() {
        return [];
    }) : Promise.resolve([]);
    return Promise.all([trP, enP, imdb, tvm]).then(function(lists) {
        var out = [],
            seen = {};
        for (var i = 0; i < lists.length; i++) {
            for (var j = 0; j < lists[i].length; j++) {
                var v = String(lists[i][j] || "").replace(/\s*\(\d{4}[^)]*\)\s*$/, "").trim();
                if (v && !seen[v.toLowerCase()]) {
                    seen[v.toLowerCase()] = 1;
                    out.push(v);
                }
            }
        }
        return out;
    });
}
var __cinemetaGetStreams = module.exports.getStreams;
module.exports.getStreams = function(id, mediaType, season, episode) {
    var raw = String(id || "");
    var mt = mediaType === "series" ? "tv" : mediaType;
    if (typeof __types !== "undefined" && __types && __types.length && __types.indexOf(mt) === -1) {
        return Promise.resolve([]);
    }
    try {
        if (/^bb-/.test(raw)) {
            __isLiveReq = true;
            if (typeof __reqCtx === "object" && __reqCtx) __reqCtx.isLiveReq = true;
        }
        if (/^__alt__:/.test(raw) || /^bb-/.test(raw) || /^\d+$/.test(raw)) return Promise.resolve(__cinemetaGetStreams(raw, mt, season, episode)).catch(function() {
            return [];
        });
        if (typeof __tmdbId === "undefined" || !__tmdbId) {
            __wantImdb = /^tt\d+$/.test(raw) ? raw : "";
            __wantYear = 0;
            __wantRuntimeMin = 0;
            __wantIsTr = false;
            __wantMt = mt;
            __wantSeason = parseInt(season, 10) || 0;
            __wantEp = parseInt(episode, 10) || 0;
            __wantAbsEp = 0;
            __aliasPool = [];
            __attOk = false;
            __attFatal = false;
            __stopRetry = false;
        }
        var h = {
            ["User-Agent"]: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            ["Accept"]: "application/json"
        };
        var primaryTitle = "";
        var bbExtra = [];
        var bbMovieFallback = null;

        function runMovieFallback() {
            if (!bbMovieFallback || mt !== "tv") return Promise.resolve([]);
            if (typeof __types === "undefined" || !__types || __types.indexOf("movie") === -1) return Promise.resolve([]);
            var wantS = parseInt(season, 10) || 1;
            var wantE = parseInt(episode, 10) || 1;
            if (wantS !== 1) return Promise.resolve([]);
            if (bbMovieFallback.tmdb && wantE === 1) {
                return Promise.resolve(__cinemetaGetStreams(bbMovieFallback.tmdb, "movie", 1, 1)).catch(function() {
                    return [];
                });
            }
            if (bbMovieFallback.tmdb && wantE > 1 && Array.isArray(bbMovieFallback.alts) && bbMovieFallback.alts[wantE - 1]) {
                var epT = String(bbMovieFallback.alts[wantE - 1] || "").trim();
                if (!epT) return Promise.resolve([]);
                __wantMt = "movie";
                __wantImdb = "";
                __setAliases([epT]);
                var epCands = __queryVariants([epT]);
                var epChain = Promise.resolve([]);
                for (var ei = 0; ei < epCands.length && ei < 3; ei++) {
                    (function(ec) {
                        epChain = epChain.then(function(acc) {
                            if (acc && acc.length) return acc;
                            if (__attFatal && !__attOk) return [];
                            return Promise.resolve(__cinemetaGetStreams("__alt__:" + encodeURIComponent(ec), "movie", 1, 1)).catch(function() {
                                return [];
                            });
                        });
                    })(epCands[ei]);
                }
                return epChain;
            }
            if (!bbMovieFallback.tmdb && wantE === 1 && typeof __bbResolve === "function") {
                return __bbResolve(raw, "movie").then(function(bbMov) {
                    if (bbMov && bbMov.tmdb) {
                        return Promise.resolve(__cinemetaGetStreams(bbMov.tmdb, "movie", 1, 1)).catch(function() {
                            return [];
                        });
                    }
                    return [];
                }).catch(function() {
                    return [];
                });
            }
            return Promise.resolve([]);
        }

        function tryPrimary() {
            if (!/^tt\d+$/.test(raw)) return Promise.resolve(__cinemetaGetStreams(raw, mt, season, episode)).catch(function() {
                return [];
            });
            var bbP = typeof __bbResolve === "function" ? __bbResolve(raw, mt).catch(function() {
                return null;
            }) : Promise.resolve(null);
            return bbP.then(function(bb) {
                if (bb && (bb.tr || bb.en || bb.orig || bb.year || bb.runtimeMin)) {
                    if (mt === "tv" && (!bb.countries || !bb.countries.length) && (!bb.genres || !bb.genres.length) && !bb.runtimeMin) {
                        bbMovieFallback = bb;
                    }
                    var metaInfo = {
                        lang: bb.lang || "",
                        runtimeMin: bb.runtimeMin || 0,
                        countries: bb.countries || [],
                        genres: bb.genres || []
                    };
                    if (typeof __scope !== "undefined" && __scope && typeof __scopeAllow === "function" && !__scopeAllow(__scope, metaInfo)) {
                        __stopRetry = true;
                        return [];
                    }
                    if (!__wantYear && Number(bb.year) >= 1900) __wantYear = Number(bb.year);
                    if (!__wantRuntimeMin && Number(bb.runtimeMin) > 0) __wantRuntimeMin = Number(bb.runtimeMin);
                    if (bb.lang) __wantLang = String(bb.lang).toLowerCase();
                    __hasTrMeta = true;
                    if (typeof __metaIsTr === "function" && __metaIsTr(metaInfo)) __wantIsTr = true;
                    var bbPrimaries = [bb.tr, bb.en, bb.orig].filter(Boolean);
                    var hasLatP = bbPrimaries.some(function(x) {
                        return /[A-Za-z0-9]/.test(String(x || ""));
                    });
                    var bbAliases = bbPrimaries.slice();
                    if (Array.isArray(bb.alts)) {
                        for (var bi = 0; bi < bb.alts.length; bi++) {
                            if (__safeAlt(bb.alts[bi], bbPrimaries, hasLatP)) bbAliases.push(bb.alts[bi]);
                        }
                    }
                    if (bbAliases.length && !__aliasPool.length) __setAliases(bbAliases);
                    var pickT = __wantIsTr ? (bb.tr || bb.orig || bb.en || "") : (bb.en || bb.orig || bb.tr || "");
                    pickT = String(pickT || "").replace(/\s*\(\d{4}[^)]*\)\s*$/, "").trim();
                    if (pickT && !__wantTitle) __wantTitle = pickT;
                    if (Array.isArray(bb.alts)) {
                        for (var ba = 0; ba < bb.alts.length; ba++) {
                            var bAlt = String(bb.alts[ba] || "").trim();
                            if (__safeAlt(bAlt, bbPrimaries, hasLatP) && /[A-Za-z0-9]/.test(bAlt)) bbExtra.push(bAlt);
                        }
                    }
                    if (bb.tr && bb.tr !== pickT) bbExtra.push(bb.tr);
                    if (bb.orig && bb.orig !== pickT && /[A-Za-z0-9]/.test(bb.orig)) bbExtra.push(bb.orig);
                    if (bb.en && bb.en !== pickT && /[A-Za-z0-9]/.test(bb.en)) bbExtra.push(bb.en);
                    if (pickT) {
                        primaryTitle = pickT;
                        return __cinemetaGetStreams("__alt__:" + encodeURIComponent(primaryTitle), mt, season, episode);
                    }
                }
                return __imdbTitle(raw, h).then(function(rawTitle) {
                    primaryTitle = rawTitle ? String(rawTitle).replace(/\s*\(\d{4}[^)]*\)\s*$/, "").trim() : "";
                    if (primaryTitle && !__aliasPool.length) __setAliases([primaryTitle]);
                    return primaryTitle ? __cinemetaGetStreams("__alt__:" + encodeURIComponent(primaryTitle), mt, season, episode) : [];
                });
            }).catch(function() {
                return [];
            }).then(function(streams) {
                if (__stopRetry) return [];
                return (streams && streams.length) ? streams : __cinemetaGetStreams(raw, mt, season, episode);
            });
        }
        return tryPrimary().then(function(streams) {
            if (streams && streams.length) return streams;
            if (__stopRetry || (__attFatal && !__attOk)) return [];
            var mfP = bbMovieFallback ? runMovieFallback() : Promise.resolve([]);
            return mfP.then(function(mfStreams) {
                if (mfStreams && mfStreams.length) return mfStreams;
                if (__stopRetry || (__attFatal && !__attOk)) return [];
                return __altTitles(raw, mt, {
                    preImdb: primaryTitle
                }).then(function(titles) {
                    if (primaryTitle) __addAlias(primaryTitle);
                    for (var ati = 0; ati < titles.length; ati++) __addAlias(titles[ati]);
                    var triedLow = primaryTitle.toLowerCase().replace(/\s+/g, " ");
                    var tried = {};
                    if (triedLow) tried[triedLow] = 1;
                    var cands = __queryVariants(bbExtra.concat(titles));
                    var chain = Promise.resolve([]);
                    var count = 0;
                    cands.forEach(function(t) {
                        var lk = t.toLowerCase().replace(/\s+/g, " ");
                        if (!lk || tried[lk] || count >= 2) return;
                        tried[lk] = 1;
                        count++;
                        chain = chain.then(function(out) {
                            if (out.length) return out;
                            if (__attFatal && !__attOk) return [];
                            return __cinemetaGetStreams("__alt__:" + encodeURIComponent(t), mt, season, episode);
                        });
                    });
                    return chain.then(function(out) {
                        if (out && out.length) return out;
                        if ((__attFatal && !__attOk) || titles.length) return [];
                        return __wdEntity(raw, mt).then(function(wd) {
                            var wtList = (wd && wd.titles) || [];
                            for (var wti = 0; wti < wtList.length; wti++) __addAlias(wtList[wti]);
                            var c2 = Promise.resolve([]);
                            __queryVariants(wtList).forEach(function(clean) {
                                var wlk = clean.toLowerCase().replace(/\s+/g, " ");
                                if (!clean || !wlk || tried[wlk]) return;
                                tried[wlk] = 1;
                                c2 = c2.then(function(acc) {
                                    if (acc.length) return acc;
                                    if (__attFatal && !__attOk) return [];
                                    return __cinemetaGetStreams("__alt__:" + encodeURIComponent(clean), mt, season, episode);
                                });
                            });
                            return c2;
                        });
                    });
                });
            });
        }).catch(function() {
            return [];
        });
    } catch (e) {
        return Promise.resolve([]);
    }
};
var __subOnly = false;
var __provName = "BigBullApp Premium";
var __langLabeled = module.exports.getStreams;
module.exports.getStreams = function(id, mediaType, season, episode) {
    var self = this;
    var args = arguments;
    var exec = function() {
        try {
            return Promise.resolve(__langLabeled.apply(self, args)).then(function(streams) {
                var canonProv = typeof __provName !== "undefined" ? String(__provName || "").trim() : "";
                var hlsFetch = typeof __origFetch === "function" ? __origFetch : (typeof fetch === "function" ? fetch : null);

                function parseRes(rawQ, allowBare) {
                    var b = String(rawQ || "").replace(/\s*\u2022.*$/, "").trim();
                    if (/\b(?:4320[pi]?|8k)\b|7680\s*[x\u00d7]\s*4320/i.test(b)) return {
                        label: "4320p",
                        rank: 4320
                    };
                    if (/\b(?:2160[pi]?|4k|uhd)\b|3840\s*[x\u00d7]\s*2160/i.test(b)) return {
                        label: "2160p",
                        rank: 2160
                    };
                    if (/\b(?:1440[pi]?|2k|qhd)\b|2560\s*[x\u00d7]\s*1440/i.test(b)) return {
                        label: "1440p",
                        rank: 1440
                    };
                    if (/\b(?:1080[pi]?|fhd|full\s*hd)\b|1920\s*[x\u00d7]\s*1080/i.test(b)) return {
                        label: "1080p",
                        rank: 1080
                    };
                    if (/\b720[pi]?\b|1280\s*[x\u00d7]\s*720/i.test(b)) return {
                        label: "720p",
                        rank: 720
                    };
                    if (/\b480[pi]?\b|854\s*[x\u00d7]\s*480|720\s*[x\u00d7]\s*480/i.test(b)) return {
                        label: "480p",
                        rank: 480
                    };
                    if (/\b360[pi]?\b|640\s*[x\u00d7]\s*360/i.test(b)) return {
                        label: "360p",
                        rank: 360
                    };
                    var m = /\b(\d{3,4})[pi]\b/i.exec(b) || (allowBare ? /^\s*(144|240|360|480|540|576|720|900|1080|1440|2160|4320)\s*$/.exec(b) : null);
                    if (m) {
                        var n = parseInt(m[1], 10) || 0;
                        if (n >= 144 && n <= 4320) return {
                            label: n + "p",
                            rank: n
                        };
                    }
                    return {
                        label: "auto",
                        rank: 0
                    };
                }

                function mapResDims(w, h) {
                    if (w >= 7000 || h >= 4000) return {
                        label: "4320p",
                        rank: 4320
                    };
                    if (w >= 3800 || h >= 2100) return {
                        label: "2160p",
                        rank: 2160
                    };
                    if (w >= 2500 || h >= 1400) return {
                        label: "1440p",
                        rank: 1440
                    };
                    if (w >= 1800 || h >= 1000) return {
                        label: "1080p",
                        rank: 1080
                    };
                    if (w >= 1200 || h >= 700) return {
                        label: "720p",
                        rank: 720
                    };
                    if (w >= 800 || h >= 460) return {
                        label: "480p",
                        rank: 480
                    };
                    if (h >= 144) return {
                        label: h + "p",
                        rank: h
                    };
                    return {
                        label: "auto",
                        rank: 0
                    };
                }

                function resolveHlsUrl(ref, baseUrl) {
                    var r = String(ref || "").trim();
                    if (!r) return "";
                    if (/^https?:\/\//i.test(r)) return r;
                    try {
                        if (typeof URL === "function") return new URL(r, baseUrl).href;
                    } catch (e) {}
                    var bm = /^(https?:\/\/[^\/]+)(\/[^?#]*)?/i.exec(String(baseUrl || ""));
                    if (!bm) return r;
                    if (r.indexOf("//") === 0) return (bm[1].indexOf("https:") === 0 ? "https:" : "http:") + r;
                    if (r.charAt(0) === "/") return bm[1] + r;
                    var bp = bm[2] || "/";
                    return bm[1] + bp.slice(0, bp.lastIndexOf("/") + 1) + r;
                }

                function cloneStream(s, overrides) {
                    var o = {};
                    for (var k in s) {
                        if (Object.prototype.hasOwnProperty.call(s, k)) o[k] = s[k];
                    }
                    for (var k2 in overrides) {
                        if (Object.prototype.hasOwnProperty.call(overrides, k2) && overrides[k2] !== undefined) o[k2] = overrides[k2];
                    }
                    return o;
                }

                function isForeignDub(hay) {
                    var h = String(hay || "");
                    if (/(?:^|[^A-Za-z0-9_\u00c0-\u024f])(?:(?:turkish|t[u\u00fc]rk[c\u00e7]e|tr)[\s._-]*(?:dublaj|dubbed|dub)|trdub)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/i.test(h)) return false;
                    var wL = typeof __wantLang === "string" ? __wantLang.toLowerCase() : "";
                    if (!/^(?:hi|ta|te|ml|kn|bn|pa|mr)$/.test(wL) && /(?:^|[^A-Za-z0-9_\u00c0-\u024f])(?:hindi|tamil|telugu|malayalam|kannada|bengali|punjabi|marathi)(?:\d{3,4}p)?(?=$|[^A-Za-z0-9_\u00c0-\u024f])/i.test(h)) return true;
                    return /(?:^|[^A-Za-z0-9_\u00c0-\u024f])(?:(?:eng(?:lish)?|ing(?:ilizce)?|en|fr(?:ench)?|frans[i\u0131]zca|vf|es(?:panol|p)?|latino|castellano|ispanyolca|it(?:alian[oa]?)?|italyanca|ru(?:ssian|s)?|rus[c\u00e7]a|de(?:utsch|german)?|almanca|ar(?:abic)?|arap[c\u00e7]a|hi(?:ndi)?|hint[c\u00e7]e|id|indo(?:nesian)?|vi(?:et)?|thuyet[\s._-]*minh|long[\s._-]*tieng|pt|dublado)[\s._-]*(?:dublaj|dubbed|dub|seslendirme)|endub|engdub|vf(?=[\s._-]|$)|latino(?=[\s._-]|$)|castellano(?=[\s._-]|$)|thuyet[\s._-]*minh|long[\s._-]*tieng|dublado)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/i.test(h);
                }

                function isTurkishDub(hay) {
                    var h = String(hay || "");
                    if (isForeignDub(h)) return false;
                    return /(?:^|[^A-Za-z0-9_\u00c0-\u024f])(?:dublaj|(?:turkish|t[u\u00fc]rk[c\u00e7]e|tr)[\s._-]*(?:dublaj|dubbed|dub)|trdub)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/i.test(h);
                }

                function isTrSubObj(sub) {
                    if (!sub) return false;
                    var lg = String(sub.language || sub.lang || "").toLowerCase().trim();
                    var nm = String(sub.name || sub.label || "").toLowerCase().trim();
                    return /^(?:tr|tur|turk|t[u\u00fc]rk)/i.test(lg) || /t[u\u00fc]rk|turkish/.test(nm);
                }

                function hasTrSub(subs) {
                    if (!Array.isArray(subs)) return false;
                    for (var i = 0; i < subs.length; i++) {
                        if (isTrSubObj(subs[i])) return true;
                    }
                    return false;
                }

                function sortAndDedupeSubs(subs) {
                    var tr = [],
                        en = [],
                        oth = [],
                        seen = {};
                    for (var i = 0; i < (subs || []).length; i++) {
                        var sub = subs[i];
                        if (!sub || !sub.url) continue;
                        var u = String(sub.url).trim();
                        if (!/^https?:\/\//i.test(u) || seen[u]) continue;
                        seen[u] = 1;
                        var item = cloneStream(sub, {
                            url: u
                        });
                        if (isTrSubObj(item)) {
                            if (!item.lang) item.lang = "tr";
                            if (!item.language) item.language = "tr";
                            if (!item.name) item.name = "T\u00fcrk\u00e7e";
                            tr.push(item);
                        } else {
                            var lg = String(item.language || item.lang || "").toLowerCase().trim();
                            if (/^(?:en|eng|english|ing)/.test(lg)) en.push(item);
                            else oth.push(item);
                        }
                    }
                    return tr.concat(en).concat(oth);
                }

                function fetchAutoTrSubs(durSec, refUrl, introSec, optTrVod) {
                    var liveReq = /^bb-/.test(String(id || "")) || (typeof __isLiveReq === "boolean" && __isLiveReq);
                    if (liveReq || !hlsFetch) return Promise.resolve([]);
                    var imdb = (typeof __wantImdb === "string" && /^tt\d+$/i.test(__wantImdb)) ? __wantImdb.toLowerCase() : (/^tt\d+$/i.test(String(id || "")) ? String(id).toLowerCase() : "");
                    var trTitle = (typeof __wantTitle === "string" ? __wantTitle.trim() : "") || (Array.isArray(__aliasPool) && __aliasPool[0] ? String(__aliasPool[0]).trim() : "");
                    if (!optTrVod && !imdb) return Promise.resolve([]);
                    if (optTrVod && (!durSec || durSec < 180 || (!imdb && !trTitle))) return Promise.resolve([]);
                    var wMt = (typeof __wantMt === "string" && __wantMt) ? __wantMt : (mediaType === "series" ? "tv" : mediaType);
                    var isTvReq = wMt !== "movie";
                    var sN = (typeof __wantSeason === "number" && __wantSeason > 0) ? __wantSeason : (parseInt(season, 10) || 1);
                    var eN = (typeof __wantEp === "number" && __wantEp > 0) ? __wantEp : (parseInt(episode, 10) || 1);
                    var idKey = imdb || "none";
                    var subPath = isTvReq ? ("series/" + idKey + ":" + sN + ":" + eN) : ("movie/" + idKey);
                    var subHdrs = {
                        ["User-Agent"]: "BigBullNuvio/1.0",
                        ["Accept"]: "application/json"
                    };
                    var camRe = /(?:^|[^a-z0-9])(?:hd-?cam|cam-?rip|cam|hd-?ts|hdts|telesync|ts|tc|dvdscr|screener|workprint|c1nem4)(?=$|[^a-z0-9])/i;
                    var forcedRe = /(?:^|[^a-z0-9])(?:forced|zorunlu|signs)(?=$|[^a-z0-9])/i;

                    function parseStremioSubList(body, maxItems, filterMeta) {
                        var list = (JSON.parse(body || "{}") || {}).subtitles || [];
                        var clean = [],
                            fallback = [],
                            seen = {};
                        for (var i = 0; i < list.length; i++) {
                            var it = list[i] || {};
                            var lg = String(it.lang || it.language || "").toLowerCase().trim();
                            if (lg !== "tur" && lg !== "tr" && lg.indexOf("turk") !== 0) continue;
                            if (isTvReq) {
                                var rs = parseInt(it.season, 10) || 0;
                                var re = parseInt(it.episode, 10) || 0;
                                if ((rs > 0 && rs !== sN) || (re > 0 && re !== eN)) continue;
                            }
                            var u = String(it.url || "").trim();
                            if (!/^https?:\/\//i.test(u) || seen[u]) continue;
                            seen[u] = 1;
                            var nm = String(it.name || "").trim() || "T\u00fcrk\u00e7e";
                            var item = {
                                url: u,
                                lang: "tr",
                                language: "tr",
                                name: nm
                            };
                            if (optTrVod) item._optTrVod = true;
                            if (filterMeta) {
                                var rel = String(it.movieReleaseName || "") + " " + String(it.subtitleFileName || "") + " " + String(it.releaseFormat || "");
                                var fpsM = Number(it.fpsMilli) || 0;
                                var bad = camRe.test(rel) || forcedRe.test(rel) || (fpsM >= 24700 && fpsM <= 25300) || fpsM >= 29500;
                                if (bad) fallback.push(item);
                                else clean.push(item);
                            } else {
                                clean.push(item);
                            }
                            if (!filterMeta && clean.length >= maxItems) break;
                        }
                        var out = clean.length ? clean : fallback;
                        return out.slice(0, maxItems);
                    }

                    function b64UrlJson(obj) {
                        var str = JSON.stringify(obj);
                        var utf8 = unescape(encodeURIComponent(str));
                        var alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
                        var out = "";
                        for (var bi = 0; bi < utf8.length; bi += 3) {
                            var b0 = utf8.charCodeAt(bi) & 255;
                            var b1 = bi + 1 < utf8.length ? (utf8.charCodeAt(bi + 1) & 255) : 0;
                            var b2 = bi + 2 < utf8.length ? (utf8.charCodeAt(bi + 2) & 255) : 0;
                            var n = (b0 << 16) | (b1 << 8) | b2;
                            out += alpha.charAt((n >> 18) & 63) + alpha.charAt((n >> 12) & 63);
                            if (bi + 1 < utf8.length) out += alpha.charAt((n >> 6) & 63);
                            if (bi + 2 < utf8.length) out += alpha.charAt(n & 63);
                        }
                        return out.replace(/\+/g, "-").replace(/\//g, "_");
                    }
                    var durB = (durSec >= 180 && durSec <= 25000) ? (optTrVod ? Math.round(durSec / 5) * 5 : Math.round(durSec / 15) * 15) : 0;
                    var introB = (!refUrl && introSec >= 3 && introSec <= 45) ? Math.round(introSec) : 0;
                    if (optTrVod) {
                        var tvObj = {
                            d: durB
                        };
                        if (introB > 0) tvObj.i = introB;
                        if (trTitle) tvObj.t = trTitle.slice(0, 100);
                        if (typeof __wantAbsEp === "number" && __wantAbsEp > 0) tvObj.a = __wantAbsEp;
                        var trVodUrl = "https://katalog.bigbullapp.com/sub/tr-vod/" + subPath + "/p_" + b64UrlJson(tvObj) + ".json";
                        return Promise.resolve().then(function() {
                            return hlsFetch(trVodUrl, {
                                headers: subHdrs
                            });
                        }).then(function(r) {
                            if (!r || !r.ok || typeof r.text !== "function") return [];
                            return r.text().then(function(body) {
                                return parseStremioSubList(body, 4, false);
                            }).catch(function() {
                                return [];
                            });
                        }).catch(function() {
                            return [];
                        });
                    }
                    var pathOpt = "";
                    if (refUrl && /^https?:\/\//i.test(refUrl) && refUrl.length <= 900) {
                        var pObj = {
                            r: refUrl
                        };
                        if (durB > 0) pObj.d = durB;
                        pathOpt = "/p_" + b64UrlJson(pObj);
                    } else if (durB > 0 && introB > 0) {
                        pathOpt = "/d" + durB + "-i" + introB;
                    } else if (durB > 0) {
                        pathOpt = "/d" + durB;
                    } else if (introB > 0) {
                        pathOpt = "/i" + introB;
                    }
                    if (typeof __wantAbsEp === "number" && __wantAbsEp > 0) {
                        var aObj = {
                            a: __wantAbsEp
                        };
                        if (durB > 0) aObj.d = durB;
                        if (refUrl && /^https?:\/\//i.test(refUrl) && refUrl.length <= 900) aObj.r = refUrl;
                        else if (introB > 0) aObj.i = introB;
                        pathOpt = "/p_" + b64UrlJson(aObj);
                    }
                    var bbSubUrl = "https://katalog.bigbullapp.com/sub/v2/" + subPath + pathOpt + ".json";
                    return Promise.resolve().then(function() {
                        return hlsFetch(bbSubUrl, {
                            headers: subHdrs
                        });
                    }).then(function(r) {
                        if (!r || !r.ok || typeof r.text !== "function") return [];
                        return r.text().then(function(body) {
                            return parseStremioSubList(body, 6, false);
                        }).catch(function() {
                            return [];
                        });
                    }).catch(function() {
                        return [];
                    });
                }

                function quickLangKey(s) {
                    var hay = String(s.title || "") + " " + String(s.name || "") + " " + String(s.quality || "") + " " + String(s.language || "");
                    if (/(?:^|[^A-Za-z0-9_\u00c0-\u024f])(?:dual[\s._-]*audio|[c\u00e7][i\u0130\u0131]ft[\s._-]*ses(?:l[i\u0130\u0131])?|dublaj\s*(?:&|ve|\+|\/)\s*altyaz[i\u0131](?:l[i\u0131])?)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/i.test(hay) || !!s.dualAudio) return "dual";
                    if (isTurkishDub(hay)) return "dub";
                    if (/altyaz|\b(?:turkish|tr)[\s._-]*sub/i.test(hay) || (Array.isArray(s.subtitles) && s.subtitles.length > 0) || __subOnly) return "sub";
                    return "";
                }

                function ensureHlsExt(urlStr) {
                    var u = String(urlStr || "");
                    if (!u || /\.m3u8(?:[?#]|$)/i.test(u) || u.indexOf("#") !== -1) return u;
                    return u + "#.m3u8";
                }

                function isBlockedStreamUrl(urlStr) {
                    var u = String(urlStr || "");
                    if (!u) return true;
                    var liveReq = /^bb-/.test(String(id || "")) || (typeof __isLiveReq === "boolean" && __isLiveReq);
                    if (!liveReq && new RegExp("(?:\\/live\\/|[-_]live[-_.\\/]|live\\.duhnet\\.tv|canli[-_]?yayin|livestream|\\/canli\\/|daioncdn\\.net\\/[^?]*live)", "i").test(u)) return true;
                    if (new RegExp("(?:\\/(?:fragman|trailer|teaser|tanitim|reklam|preroll|pre-roll|adserver|ads?\\/)|[_-](?:fragman|trailer|teaser|reklam|preroll)\\.(?:mp4|m3u8)|diziroom\\.|video\\.twimg\\.com\\/amplify_video\\/)", "i").test(u)) return true;
                    return false;
                }

                function isTls403Host(urlStr) {
                    return new RegExp("(?:^|\\/\\/|\\.)pichive\\.online(?:\\/|:|$)", "i").test(String(urlStr || ""));
                }

                function isShortAllowed() {
                    var wMin = typeof __wantRuntimeMin === "number" ? __wantRuntimeMin : 0;
                    return (typeof __scope === "string" && __scope === "short") || (wMin > 0 && wMin <= 5);
                }

                function sumExtinf(txt) {
                    var rawTxt = String(txt || "");
                    var lines = rawTxt.split(/\r?\n/);
                    var dur = 0;
                    var segCount = 0;
                    var seg0 = "";
                    var discont = 0;
                    var introDur = 0;
                    for (var i = 0; i < lines.length; i++) {
                        var ln = lines[i].trim();
                        if (!ln) continue;
                        if (/^#EXT-X-DISCONTINUITY\b/i.test(ln)) {
                            if (discont === 0) introDur = dur;
                            discont++;
                        } else if (ln.indexOf("#EXTINF:") === 0) {
                            var em = /^#EXTINF:\s*([0-9]+(?:\.[0-9]+)?)/i.exec(ln);
                            if (em) {
                                dur += parseFloat(em[1]) || 0;
                                segCount++;
                            }
                        } else if (ln.charAt(0) !== "#" && !seg0) {
                            seg0 = ln;
                        }
                    }
                    var seqM = /#EXT-X-MEDIA-SEQUENCE:\s*(\d+)/i.exec(rawTxt);
                    return {
                        durSec: dur,
                        introSec: (discont > 0 && introDur >= 3 && introDur <= 45) ? Math.round(introDur) : 0,
                        segCount: segCount,
                        endlist: /#EXT-X-ENDLIST/i.test(rawTxt),
                        isEvent: /#EXT-X-PLAYLIST-TYPE\s*:\s*EVENT/i.test(rawTxt),
                        isVodTag: /#EXT-X-PLAYLIST-TYPE\s*:\s*VOD/i.test(rawTxt),
                        mediaSeq: seqM ? (parseInt(seqM[1], 10) || 0) : 0,
                        seg0: seg0
                    };
                }

                function durationOk(durSec, endlist) {
                    if (!durSec || durSec <= 0) return false;
                    var wMin = typeof __wantRuntimeMin === "number" ? __wantRuntimeMin : 0;
                    var wMt = typeof __wantMt === "string" ? __wantMt : "";
                    var wTr = typeof __wantIsTr === "boolean" ? __wantIsTr : false;
                    var allowShort = isShortAllowed();
                    if (!allowShort) {
                        var isKidsScope = typeof __scope === "string" && __scope === "kids";
                        var isDocScope = typeof __scope === "string" && __scope === "doc";
                        var minSec = isKidsScope ? 60 : (isDocScope ? 90 : (wMt === "movie" ? 240 : 180));
                        if (durSec < minSec) return false;
                    }
                    if (endlist && wMin >= 15 && durSec >= 180) {
                        var wantSec = wMin * 60;
                        if (wMt === "movie" && wMin >= 45) {
                            if (durSec < wantSec * 0.72 || durSec > wantSec * 1.40) return false;
                        } else if (wMt === "tv" && wMin >= 20) {
                            if (!isKidsScope && durSec < Math.min(wantSec * 0.45, 2100)) return false;
                            if (!wTr && durSec > wantSec * 2.15) return false;
                            if (wTr && wMin < 45 && durSec > wantSec * 1.75) return false;
                            if (wTr && durSec > 10800) return false;
                        }
                    }
                    return true;
                }

                function probeSeg0(segUrl, hdrs) {
                    if (!hlsFetch || !segUrl) return Promise.resolve(false);
                    var sh = {};
                    if (hdrs)
                        for (var k in hdrs)
                            if (Object.prototype.hasOwnProperty.call(hdrs, k)) sh[k] = hdrs[k];
                    if (!sh.Range && !sh.range) sh.Range = "bytes=0-63";
                    return Promise.resolve().then(function() {
                        return hlsFetch(segUrl, {
                            headers: sh
                        });
                    }).then(function(r) {
                        if (!r) return true;
                        if (r.status === 403 && isTls403Host(segUrl)) return true;
                        if (r.status === 0 || r.status === 403 || r.status === 404 || r.status === 410 || r.status === 451 || r.status >= 500) return false;
                        var ct = r.headers && typeof r.headers.get === "function" ? String(r.headers.get("content-type") || "") : "";
                        if (/text\/html|application\/json/i.test(ct) && typeof r.text === "function") {
                            return r.text().then(function(t) {
                                if (/^\s*(?:<!doctype|<html|<head|<body|<title|\{\s*"(?:error|message|status)")/i.test(String(t || "").slice(0, 256))) return false;
                                return true;
                            }).catch(function() {
                                return true;
                            });
                        }
                        return true;
                    }).catch(function() {
                        return true;
                    });
                }

                function validateMediaPlaylist(mediaUrl, mediaTxt, hdrs) {
                    var bad = {
                        valid: false,
                        durSec: 0,
                        introSec: 0
                    };
                    if (!mediaTxt || mediaTxt.indexOf("#EXTM3U") === -1) return Promise.resolve(bad);
                    var info = sumExtinf(mediaTxt);
                    if (info.isEvent) return Promise.resolve(bad);
                    var allowLive = (/^bb-/.test(String(id || "")) || (typeof __isLiveReq === "boolean" && __isLiveReq)) && !info.endlist && !info.isVodTag;
                    if (allowLive) {
                        if (info.segCount <= 0 || !info.seg0) return Promise.resolve(bad);
                    } else {
                        if (!info.endlist && !(info.isVodTag && info.durSec >= 180)) return Promise.resolve(bad);
                        if (info.segCount <= 0 || info.durSec <= 0 || !info.seg0) return Promise.resolve(bad);
                        if (!durationOk(info.durSec, true)) return Promise.resolve(bad);
                    }
                    var segUrl = resolveHlsUrl(info.seg0, mediaUrl);
                    return probeSeg0(segUrl, hdrs).then(function(ok) {
                        return {
                            valid: ok,
                            durSec: Math.round(info.durSec || 0),
                            introSec: info.introSec || 0
                        };
                    });
                }

                function parseMp4Duration(buf) {
                    if (!buf || typeof Uint8Array !== "function") return 0;
                    var b = new Uint8Array(buf);
                    var n = b.length;
                    for (var i = 0; i + 24 < n; i++) {
                        if (b[i] === 0x6d && b[i + 1] === 0x76 && b[i + 2] === 0x68 && b[i + 3] === 0x64) {
                            var ver = b[i + 4];
                            if (ver === 0 && i + 24 <= n) {
                                var ts0 = ((b[i + 16] << 24) >>> 0) | (b[i + 17] << 16) | (b[i + 18] << 8) | b[i + 19];
                                var d0 = ((b[i + 20] << 24) >>> 0) | (b[i + 21] << 16) | (b[i + 22] << 8) | b[i + 23];
                                if (ts0 > 0 && d0 > 0) return d0 / ts0;
                            } else if (ver === 1 && i + 36 <= n) {
                                var ts1 = ((b[i + 24] << 24) >>> 0) | (b[i + 25] << 16) | (b[i + 26] << 8) | b[i + 27];
                                var hi = ((b[i + 28] << 24) >>> 0) | (b[i + 29] << 16) | (b[i + 30] << 8) | b[i + 31];
                                var lo = ((b[i + 32] << 24) >>> 0) | (b[i + 33] << 16) | (b[i + 34] << 8) | b[i + 35];
                                var d1 = hi * 4294967296 + lo;
                                if (ts1 > 0 && d1 > 0) return d1 / ts1;
                            }
                        }
                    }
                    return 0;
                }

                function probeDirectStream(s) {
                    if (!hlsFetch || !s || !s.url) return Promise.resolve([s]);
                    if (isBlockedStreamUrl(s.url)) return Promise.resolve([]);
                    var sh = {};
                    if (s.headers)
                        for (var k in s.headers)
                            if (Object.prototype.hasOwnProperty.call(s.headers, k)) sh[k] = s.headers[k];
                    if (!sh.Range && !sh.range) sh.Range = "bytes=0-65535";
                    return Promise.resolve().then(function() {
                        return hlsFetch(s.url, {
                            headers: sh
                        });
                    }).then(function(r) {
                        if (!r) return [s];
                        if (r.status === 403 && isTls403Host(s.url)) return [s];
                        if (r.status === 0 || r.status === 403 || r.status === 404 || r.status === 410 || r.status === 451 || r.status >= 500) return [];
                        if (!r.ok) return [s];
                        var ct = r.headers && typeof r.headers.get === "function" ? String(r.headers.get("content-type") || "") : "";
                        if (/text\/html|application\/json/i.test(ct)) return [];
                        if (/mpegurl/i.test(ct)) return probeHlsStream(s);
                        var cr = r.headers && typeof r.headers.get === "function" ? String(r.headers.get("content-range") || "") : "";
                        var cl = r.headers && typeof r.headers.get === "function" ? String(r.headers.get("content-length") || "") : "";
                        var totalBytes = 0;
                        var crm = /\/(\d+)$/.exec(cr);
                        if (crm) totalBytes = parseInt(crm[1], 10) || 0;
                        else if (r.status === 200 && cl) totalBytes = parseInt(cl, 10) || 0;
                        if (!isShortAllowed() && totalBytes > 0) {
                            var isKidsS = typeof __scope === "string" && __scope === "kids";
                            var minBytes = isKidsS ? 1000000 : ((typeof __wantMt === "string" && __wantMt === "movie") ? 5000000 : 2000000);
                            if (totalBytes < minBytes) return [];
                        }
                        if (typeof r.arrayBuffer === "function" && (r.status === 206 || (totalBytes > 0 && totalBytes <= 262144))) {
                            return r.arrayBuffer().then(function(ab) {
                                if (ab && ab.byteLength >= 7 && typeof Uint8Array === "function") {
                                    var head = new Uint8Array(ab, 0, Math.min(ab.byteLength, 16));
                                    if (head[0] === 0x23 && head[1] === 0x45 && head[2] === 0x58 && head[3] === 0x54 && head[4] === 0x4d && head[5] === 0x33 && head[6] === 0x55) {
                                        return probeHlsStream(s);
                                    }
                                    var mp4Dur = parseMp4Duration(ab);
                                    if (mp4Dur > 0 && !durationOk(mp4Dur, true)) return [];
                                    if (mp4Dur > 0) return [cloneStream(s, {
                                        _durSec: Math.round(mp4Dur)
                                    })];
                                }
                                return [s];
                            }).catch(function() {
                                return [s];
                            });
                        }
                        if (r.body && typeof r.body.cancel === "function") try {
                            r.body.cancel();
                        } catch (e) {}
                        return [s];
                    }).catch(function() {
                        return [s];
                    });
                }

                function probeHlsStream(s) {
                    if (!hlsFetch || !s || !s.url) return Promise.resolve([s]);
                    if (isBlockedStreamUrl(s.url)) return Promise.resolve([]);
                    return Promise.resolve().then(function() {
                        return hlsFetch(s.url, {
                            headers: s.headers || {}
                        });
                    }).then(function(r) {
                        if (!r) return [s];
                        if (r.status === 403 && isTls403Host(s.url)) return [s];
                        if (r.status === 0 || r.status === 403 || r.status === 404 || r.status === 410 || r.status === 451 || r.status >= 500) return [];
                        if (!r.ok || typeof r.text !== "function") return [s];
                        return r.text().then(function(txt) {
                            if (!txt || txt.indexOf("#EXTM3U") === -1) return [];
                            if (txt.indexOf("#EXT-X-STREAM-INF:") === -1) {
                                return validateMediaPlaylist(s.url, txt, s.headers || {}).then(function(vr) {
                                    if (!vr || !vr.valid) return [];
                                    var fixedUrl = ensureHlsExt(s.url);
                                    var ov = {
                                        _durSec: vr.durSec || 0,
                                        _introSec: vr.introSec || 0
                                    };
                                    if (fixedUrl !== s.url) ov.url = fixedUrl;
                                    return [cloneStream(s, ov)];
                                });
                            }
                            var hasSepAudio = /#EXT-X-MEDIA:[^\r\n]*TYPE=AUDIO/i.test(txt) || new RegExp("video\\.twimg\\.com", "i").test(String(s.url));
                            var hasSepSub = /#EXT-X-MEDIA:[^\r\n]*TYPE=SUBTITLES/i.test(txt);
                            var audioLines = txt.match(/#EXT-X-MEDIA:[^\r\n]*TYPE=AUDIO[^\r\n]*/gi) || [];
                            var hasTrAudio = false,
                                hasOtherAudio = false;
                            for (var ali = 0; ali < audioLines.length; ali++) {
                                var al = audioLines[ali];
                                var alm = /LANGUAGE="([^"]+)"/i.exec(al);
                                var anm = /NAME="([^"]+)"/i.exec(al);
                                var aLang = (alm ? alm[1] : "").toLowerCase().trim();
                                var aName = (anm ? anm[1] : "").toLowerCase().trim();
                                var isTrA = /^(?:tr|tur)\b/.test(aLang) || /t[u\u00fc]rk|turkish/.test(aName);
                                if (isTrA) hasTrAudio = true;
                                else if (aLang || aName) hasOtherAudio = true;
                            }
                            var hlsDualAudio = hasTrAudio && hasOtherAudio;
                            var hlsTrOnlyAudio = hasTrAudio && !hasOtherAudio;
                            var subLines = txt.match(/#EXT-X-MEDIA:[^\r\n]*TYPE=SUBTITLES[^\r\n]*/gi) || [];
                            var hlsTrSub = false;
                            var hlsRefSubUrl = "";
                            var hlsRefSubPrio = 99;
                            for (var sli = 0; sli < subLines.length; sli++) {
                                var sl = subLines[sli];
                                var slm = /LANGUAGE="([^"]+)"/i.exec(sl);
                                var snm = /NAME="([^"]+)"/i.exec(sl);
                                var sum = /URI="([^"]+)"/i.exec(sl);
                                var sLang = (slm ? slm[1] : "").toLowerCase().trim();
                                var sName = (snm ? snm[1] : "").toLowerCase().trim();
                                if (/^(?:tr|tur)\b/.test(sLang) || /t[u\u00fc]rk|turkish/.test(sName)) {
                                    hlsTrSub = true;
                                } else if (sum && sum[1]) {
                                    var prio = /^(?:en|eng)\b/.test(sLang) || /english/.test(sName) ? 1 : (/^(?:it|es|de|fr|ro|pt)\b/.test(sLang) ? 2 : 3);
                                    if (prio < hlsRefSubPrio) {
                                        hlsRefSubPrio = prio;
                                        hlsRefSubUrl = resolveHlsUrl(sum[1], s.url);
                                    }
                                }
                            }
                            var lines = txt.split(/\r?\n/);
                            var variants = [];
                            for (var li = 0; li < lines.length; li++) {
                                var ln = lines[li].trim();
                                if (ln.indexOf("#EXT-X-STREAM-INF:") !== 0) continue;
                                var rm = /RESOLUTION\s*=\s*(\d+)x(\d+)/i.exec(ln);
                                var bwm = /BANDWIDTH\s*=\s*(\d+)/i.exec(ln);
                                var cdm = /CODECS\s*=\s*"([^"]+)"/i.exec(ln);
                                var vUrl = "";
                                for (var lj = li + 1; lj < lines.length; lj++) {
                                    var nl = lines[lj].trim();
                                    if (!nl) continue;
                                    if (nl.charAt(0) === "#") {
                                        if (nl.indexOf("#EXT-X-STREAM-INF:") === 0) break;
                                        continue;
                                    }
                                    vUrl = resolveHlsUrl(nl, s.url);
                                    li = lj;
                                    break;
                                }
                                if (!vUrl) continue;
                                var dim = rm ? mapResDims(parseInt(rm[1], 10) || 0, parseInt(rm[2], 10) || 0) : {
                                    label: "auto",
                                    rank: 0
                                };
                                var bw = bwm ? (parseInt(bwm[1], 10) || 0) : 0;
                                if (dim.rank === 0 && bw > 0) {
                                    if (bw >= 3500000) dim = {
                                        label: "1080p",
                                        rank: 1080
                                    };
                                    else if (bw >= 1500000) dim = {
                                        label: "720p",
                                        rank: 720
                                    };
                                }
                                variants.push({
                                    url: vUrl,
                                    label: dim.label,
                                    rank: dim.rank,
                                    bw: bw,
                                    codecs: cdm ? cdm[1] : ""
                                });
                            }
                            if (!variants.length) return [];
                            variants.sort(function(a, b) {
                                return (b.rank - a.rank) || (b.bw - a.bw);
                            });
                            var checkV = variants[0];
                            return Promise.resolve().then(function() {
                                return hlsFetch(checkV.url, {
                                    headers: s.headers || {}
                                });
                            }).then(function(vr) {
                                if (!vr) return {
                                    valid: true,
                                    durSec: 0,
                                    introSec: 0
                                };
                                if (vr.status === 403 && isTls403Host(checkV.url)) return {
                                    valid: true,
                                    durSec: 0,
                                    introSec: 0
                                };
                                if (vr.status === 0 || vr.status === 403 || vr.status === 404 || vr.status === 410 || vr.status === 451 || vr.status >= 500) return {
                                    valid: false,
                                    durSec: 0,
                                    introSec: 0
                                };
                                if (!vr.ok || typeof vr.text !== "function") return {
                                    valid: true,
                                    durSec: 0,
                                    introSec: 0
                                };
                                return vr.text().then(function(vTxt) {
                                    return validateMediaPlaylist(checkV.url, vTxt, s.headers || {});
                                });
                            }).catch(function() {
                                return {
                                    valid: true,
                                    durSec: 0,
                                    introSec: 0
                                };
                            }).then(function(vRes) {
                                if (!vRes || !vRes.valid) return [];
                                var metaOv = {
                                    _durSec: vRes.durSec || 0,
                                    _introSec: vRes.introSec || 0,
                                    _hasHlsTrSub: !!hlsTrSub,
                                    _refSubUrl: hlsRefSubUrl || ""
                                };
                                if (hasSepAudio || hasSepSub) {
                                    var topV = variants[0];
                                    var sepOv = cloneStream(metaOv, {
                                        url: ensureHlsExt(s.url),
                                        quality: topV.rank > 0 ? topV.label : s.quality,
                                        bandwidth: topV.bw || s.bandwidth,
                                        codecs: topV.codecs || s.codecs
                                    });
                                    if (hlsDualAudio) sepOv.dualAudio = true;
                                    else if (hlsTrOnlyAudio && !quickLangKey(s)) sepOv.language = "T\u00fcrk\u00e7e Dublaj";
                                    else if (hlsTrSub && !quickLangKey(s)) sepOv.language = "T\u00fcrk\u00e7e Altyaz\u0131";
                                    return [cloneStream(s, sepOv)];
                                }
                                var ranked = [];
                                for (var rvi = 0; rvi < variants.length; rvi++) {
                                    if (variants[rvi].rank > 0) ranked.push(variants[rvi]);
                                }
                                if (!ranked.length) {
                                    var fbOv = cloneStream(metaOv, {
                                        url: ensureHlsExt(s.url)
                                    });
                                    if (hlsTrSub && !quickLangKey(s)) fbOv.language = "T\u00fcrk\u00e7e Altyaz\u0131";
                                    return [cloneStream(s, fbOv)];
                                }
                                var hd = [];
                                for (var vi = 0; vi < ranked.length; vi++) {
                                    if (ranked[vi].rank >= 720) hd.push(ranked[vi]);
                                }
                                var chosen = hd.length ? hd : [ranked[0]];
                                var out = [];
                                for (var ci = 0; ci < chosen.length; ci++) {
                                    var cv = chosen[ci];
                                    var vOv = cloneStream(metaOv, {
                                        url: ensureHlsExt(cv.url),
                                        quality: cv.label,
                                        bandwidth: cv.bw || s.bandwidth,
                                        codecs: cv.codecs || s.codecs
                                    });
                                    if (hlsTrSub && !quickLangKey(s)) vOv.language = "T\u00fcrk\u00e7e Altyaz\u0131";
                                    out.push(cloneStream(s, vOv));
                                }
                                return out;
                            });
                        });
                    }).catch(function() {
                        return [s];
                    });
                }

                function fmtBitrate(bw) {
                    var n = Number(bw) || 0;
                    if (n > 100000000) return "";
                    if (n >= 100000) return (n / 1000000).toFixed(1) + " Mbps";
                    if (n >= 1000) return Math.round(n / 1000) + " Kbps";
                    return "";
                }

                function fmtCodecs(raw, hay) {
                    var pick = function(v) {
                        var c = String(v || "");
                        if (!c) return [];
                        var o = [];
                        if (/(?:^|[^a-z0-9])(?:hev1|hvc1|hevc|h\.?265|x265)(?=$|[^a-z0-9])/i.test(c)) o.push("H.265");
                        else if (/(?:^|[^a-z0-9])(?:avc1?|h\.?264|x264)(?=$|[^a-z0-9])/i.test(c)) o.push("H.264");
                        else if (/(?:^|[^a-z0-9])(?:av01|av1)(?=$|[^a-z0-9])/i.test(c)) o.push("AV1");
                        else if (/(?:^|[^a-z0-9])vp0?9(?=$|[^a-z0-9])/i.test(c)) o.push("VP9");
                        if (/(?:^|[^a-z0-9])(?:mp4a|aac)(?=$|[^a-z0-9])/i.test(c)) o.push("AAC");
                        else if (/(?:^|[^a-z0-9])(?:ec-?3|eac3)(?=$|[^a-z0-9])/i.test(c)) o.push("EAC3");
                        else if (/(?:^|[^a-z0-9])(?:ac-?3|ac3)(?=$|[^a-z0-9])/i.test(c)) o.push("AC3");
                        else if (/(?:^|[^a-z0-9])opus(?=$|[^a-z0-9])/i.test(c)) o.push("Opus");
                        return o;
                    };
                    var pri = String(raw || "").trim();
                    var out = pri ? pick(pri) : [];
                    return out.length ? out : pick(hay);
                }

                function stripTech(str, stripRes) {
                    var t = String(str || "").replace(/\[(?:HLS|MP4|TR Dublaj|T\u00fcrk\u00e7e Dublaj|T\u00fcrk\u00e7e Altyaz[i\u0131](?:l[i\u0131])?|Altyaz[i\u0131]l[i\u0131]|Multi[\s._-]*Subs?|Multi[\s._-]*Subtitles?|\u00c7oklu Altyaz[i\u0131]|Dual[\s._-]*Audio|\u00c7ift Ses(?:l[i\u0131])?|Turkish[\s._-]*(?:Sub|Dub))\]|\((?:HLS|MP4)\)/gi, " ").replace(/(^|[^A-Za-z0-9_\u00c0-\u024f])(?:dual[\s._-]*audio|[c\u00e7][i\u0130\u0131]ft[\s._-]*ses(?:l[i\u0130\u0131])?|multi[\s._-]*subs?|multi[\s._-]*subtitles?|[c\u00e7]oklu[\s._-]*altyaz[i\u0131]|(?:turkish|t[u\u00fc]rk[c\u00e7]e|tr)[\s._-]*(?:dublaj|dubbed|dub|altyaz[i\u0131](?:l[i\u0131])?|sub(?:titles?)?))(?=$|[^A-Za-z0-9_\u00c0-\u024f])/gi, "$1 ").replace(/(^|[^A-Za-z0-9_\u00c0-\u024f])(?:dublaj|dubbed|dub|altyaz[i\u0131](?:l[i\u0131])?|sub(?:titles?)?|turkish|t[u\u00fc]rk[c\u00e7]e)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/gi, "$1 ").replace(/(^|[^A-Za-z0-9_\u00c0-\u024f])\d+(?:[.,]\d+)?\s*(?:mbps|kbps)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/gi, "$1 ").replace(/(^|[^A-Za-z0-9_\u00c0-\u024f])(?:hls|mp4|h\.?26[45]|hevc|avc1?|av1|vp9|aac|eac3|ac3|opus)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/gi, "$1 ");
                    if (stripRes) {
                        t = t.replace(/(^|[^A-Za-z0-9_\u00c0-\u024f])(?:\d{3,4}[pi]|4k|uhd|2k|qhd|fhd|sd|auto|direct)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/gi, "$1 ");
                    }
                    return t.replace(/\(\s*\)|\[\s*\]/g, " ").replace(/\s*[-\u2013:|\u2022&]\s*/g, " ").replace(/\s+/g, " ").trim();
                }

                function cleanName(rawN) {
                    if (canonProv) return canonProv;
                    var n = String(rawN || "").trim();
                    if (!n || /\[object/i.test(n)) return "BigBull";
                    n = stripTech(n, false);
                    return n || "BigBull";
                }

                function cleanSource(rawTitle, provName, rawN) {
                    var t = String(rawTitle || "").trim();
                    if (!t) return "";
                    var prefixes = [provName, rawN];
                    for (var pi = 0; pi < prefixes.length; pi++) {
                        var p = String(prefixes[pi] || "").trim();
                        if (!p) continue;
                        var esc = p.replace(/[.*+?^$()|[\]\\{}]/g, "\\$&");
                        t = t.replace(new RegExp("^" + esc + "\\s*[-\\u2013:|\\u2022]?\\s*", "i"), "");
                    }
                    t = stripTech(t, true);
                    if (provName && t.toLowerCase() === provName.toLowerCase()) return "";
                    if (rawN && t.toLowerCase() === rawN.toLowerCase()) return "";
                    if (/^kaynak$/i.test(t)) return "";
                    if (t.length > 40) t = t.slice(0, 40).trim();
                    return t;
                }

                function finalize(list) {
                    var wrapped = [];
                    for (var i = 0; i < list.length; i++) {
                        var s = list[i];
                        if (!s) continue;
                        if (isBlockedStreamUrl(s.url)) continue;
                        if (typeof __wantImdb === "string" && /^tt\d+$/.test(__wantImdb)) {
                            var suIm = /(?:^|[\/?&=])(tt\d{6,9})(?=$|[\/?&#.])/i.exec(String(s.url || ""));
                            if (suIm && suIm[1].toLowerCase() !== __wantImdb.toLowerCase()) continue;
                        }
                        var rawQ = String(s.quality || "");
                        var rawTitle = String(s.title || "");
                        var rawName = String(s.name || "").trim();
                        var rawLang = String(s.language || "");
                        var provName = cleanName(rawName);
                        var rInfo = parseRes(rawQ, true);
                        if (rInfo.rank === 0 && rawTitle) {
                            var tRes = parseRes(rawTitle, false);
                            if (tRes.rank > 0) rInfo = tRes;
                        }
                        if (Array.isArray(s.subtitles) && s.subtitles.length) {
                            s.subtitles = sortAndDedupeSubs(s.subtitles);
                        }
                        var hay = rawTitle + " " + rawName + " " + rawQ + " " + rawLang;
                        var subLangs = {},
                            subCount = 0,
                            nonOptSubCount = 0;
                        if (Array.isArray(s.subtitles)) {
                            for (var si = 0; si < s.subtitles.length; si++) {
                                var sub = s.subtitles[si];
                                if (!sub) continue;
                                var isOptSub = !!sub._optTrVod;
                                delete sub._optTrVod;
                                if (isOptSub) continue;
                                var sl = String(sub.language || sub.lang || "").toLowerCase().trim();
                                if (!sl || /^(?:tr(?:$|[-_])|tur|t[u\u00fc]rk)/.test(sl)) nonOptSubCount++;
                                var sk = sl || ("#" + si);
                                if (!subLangs[sk]) {
                                    subLangs[sk] = 1;
                                    subCount++;
                                }
                            }
                        }
                        var foreignDub = isForeignDub(hay);
                        var hasDual = /(?:^|[^A-Za-z0-9_\u00c0-\u024f])(?:dual[\s._-]*audio|[c\u00e7][i\u0130\u0131]ft[\s._-]*ses(?:l[i\u0130\u0131])?|dublaj\s*(?:&|ve|\+|\/)\s*altyaz[i\u0131](?:l[i\u0131])?)(?=$|[^A-Za-z0-9_\u00c0-\u024f])/i.test(hay) || !!s.dualAudio;
                        var hasDub = isTurkishDub(hay);
                        var hasMultiSub = /(?:^|[^A-Za-z0-9_\u00c0-\u024f])(?:multi[\s._-]*subs?|multi[\s._-]*subtitles?|[c\u00e7]oklu[\s._-]*altyaz[i\u0131])(?=$|[^A-Za-z0-9_\u00c0-\u024f])/i.test(hay) || subCount >= 2;
                        var hasSub = /altyaz|\b(?:turkish|tr)[\s._-]*sub/i.test(hay) || nonOptSubCount > 0 || (!hasDub && !hasDual && !foreignDub && __subOnly);
                        var trTag = hasDual ? "\u00c7ift Ses" : hasDub ? "T\u00fcrk\u00e7e Dublaj" : hasMultiSub ? "\u00c7oklu Altyaz\u0131" : hasSub ? "T\u00fcrk\u00e7e Altyaz\u0131" : "";
                        s.name = provName;
                        delete s.language;
                        delete s._durSec;
                        delete s._introSec;
                        delete s._hasHlsTrSub;
                        delete s._refSubUrl;
                        if (s.size != null) {
                            var sz = String(s.size).trim();
                            if (!/^\d+(?:[.,]\d+)?\s*(?:KB|MB|GB|TB|GiB|MiB)$/i.test(sz)) {
                                delete s.size;
                            } else {
                                s.size = sz;
                            }
                        }
                        s.quality = trTag ? (rInfo.label + " \u2022 " + trTag) : rInfo.label;
                        var srcLbl = cleanSource(rawTitle, provName, rawName);
                        var bitrate = fmtBitrate(s.bandwidth);
                        var uLow = String(s.url || "").toLowerCase();
                        var container = (/\.m3u8(?:\?|#|$)|\/hls\/|\[hls\]|\bhls\b/i.test(uLow + " " + rawTitle)) ? "HLS" : (/\.mp4(?:\?|#|$)|\[mp4\]|\bmp4\b/i.test(uLow + " " + rawTitle) ? "MP4" : "");
                        var codecs = fmtCodecs(s.codecs, hay);
                        var deskParts = [rInfo.label];
                        if (bitrate) deskParts.push(bitrate);
                        if (container) deskParts.push(container);
                        for (var ci = 0; ci < codecs.length; ci++) deskParts.push(codecs[ci]);
                        if (trTag) deskParts.push(trTag);
                        s.title = provName + (srcLbl ? " (" + srcLbl + ")" : "") + " \u2022 " + deskParts.join(" \u2022 ");
                        var langKey = hasDual ? "dual" : (hasDub ? "dub" : (hasSub ? "sub" : ""));
                        wrapped.push({
                            s: s,
                            rank: rInfo.rank,
                            bw: Number(s.bandwidth) || 0,
                            idx: i,
                            langKey: langKey,
                            foreignDub: foreignDub,
                            src: srcLbl
                        });
                    }
                    var keepNonForeign = [];
                    for (var nf2 = 0; nf2 < wrapped.length; nf2++) {
                        if (!wrapped[nf2].foreignDub) keepNonForeign.push(wrapped[nf2]);
                    }
                    wrapped = keepNonForeign;

                    function langPrio(lk) {
                        return lk === "dual" ? 3 : (lk === "dub" ? 2 : 1);
                    }
                    wrapped.sort(function(a, b) {
                        return (langPrio(b.langKey) - langPrio(a.langKey)) || (b.rank - a.rank) || (b.bw - a.bw) || (a.idx - b.idx);
                    });
                    var seenUrl = {};
                    var uniq = [];
                    for (var u = 0; u < wrapped.length; u++) {
                        var uk = String((wrapped[u].s && wrapped[u].s.url) || "").trim() || ("#" + wrapped[u].idx);
                        if (Object.prototype.hasOwnProperty.call(seenUrl, uk)) continue;
                        seenUrl[uk] = 1;
                        uniq.push(wrapped[u]);
                    }
                    if (!uniq.length) return [];
                    var picked = [];
                    var pickedKeys = {};
                    for (var js = 0; js < uniq.length && picked.length < 10; js++) {
                        var pk = playerKey(uniq[js].s.url, uniq[js].src, uniq[js].langKey);
                        if (Object.prototype.hasOwnProperty.call(pickedKeys, pk)) continue;
                        pickedKeys[pk] = 1;
                        picked.push(uniq[js]);
                    }
                    if (picked.length === 1) {
                        for (var j = 1; j < uniq.length; j++) {
                            if (uniq[j].rank >= 720 || uniq[j].rank === 0) {
                                if (uniq[j].rank !== picked[0].rank || picked[0].rank === 0) {
                                    picked.push(uniq[j]);
                                    break;
                                }
                            }
                        }
                    }
                    var labelCount = {};
                    for (var lc = 0; lc < picked.length; lc++) {
                        var lq = "$" + picked[lc].s.quality;
                        labelCount[lq] = (labelCount[lq] || 0) + 1;
                    }
                    for (var ln = 0; ln < picked.length; ln++) {
                        var pq = String(picked[ln].s.quality || "");
                        if (labelCount["$" + pq] > 1) picked[ln].s.quality = pq + " \u2022 " + (picked[ln].src || "Kaynak " + (ln + 1));
                    }
                    if (picked.length >= 2) {
                        var needZws = false;
                        for (var pi2 = 1; pi2 < picked.length; pi2++) {
                            if (String(picked[pi2 - 1].s.quality || "").toLowerCase() > String(picked[pi2].s.quality || "").toLowerCase()) {
                                needZws = true;
                                break;
                            }
                        }
                        if (needZws) {
                            var zws = "";
                            for (var pi3 = 0; pi3 < picked.length; pi3++) {
                                zws += "\u200b";
                                picked[pi3].s.quality = zws + String(picked[pi3].s.quality || "");
                            }
                        }
                    }
                    var outPicked = [];
                    for (var po = 0; po < picked.length; po++) outPicked.push(picked[po].s);
                    return outPicked;
                }

                function playerKey(u, src, lang) {
                    var hm = /^https?:\/\/([^\/:?#]+)/i.exec(String(u || ""));
                    var host = hm ? hm[1].toLowerCase().split(".").slice(-2).join(".") : "";
                    return host + "|" + String(src || "").toLowerCase() + "|" + (lang || "orig");
                }
                var rawList = streams || [];
                if (!rawList.length || !hlsFetch) return finalize(rawList);
                var hasUhdLang = {};
                for (var ri = 0; ri < rawList.length; ri++) {
                    var rs = rawList[ri];
                    if (!rs) continue;
                    var rr = parseRes(String(rs.quality || ""), true);
                    if (rr.rank === 0 && rs.title) rr = parseRes(String(rs.title || ""), false);
                    if (rr.rank >= 2160) hasUhdLang[quickLangKey(rs)] = 1;
                }

                function isHlsCandidate(pu, title) {
                    return /\.m3u8(?:[?#]|$)|#\.m3u8|\/hls2?\/|\/secure-hls\/|\/nm\.php|master\.txt|\/sheila\/|\/list\/|\/m3u\/|\/api\/stream\.php|\/media-relay\.php|\/play\?.*(?:m3u8|id=)|\/vs\//i.test(pu) || /\[hls\]/i.test(String(title || ""));
                }
                var probeOrder = [];
                for (var oi = 0; oi < rawList.length; oi++) {
                    if (!rawList[oi]) continue;
                    var orr = parseRes(String(rawList[oi].quality || ""), true);
                    if (orr.rank === 0 && rawList[oi].title) orr = parseRes(String(rawList[oi].title || ""), false);
                    probeOrder.push({
                        i: oi,
                        rank: orr.rank || 1080
                    });
                }
                probeOrder.sort(function(a, b) {
                    return (b.rank - a.rank) || (a.i - b.i);
                });
                var probeIdx = [];
                var probeSeenUrl = {};
                for (var pass = 0; pass < 4 && probeIdx.length < (pass === 0 ? 10 : 4); pass++) {
                    var probeLangSeen = {};
                    var addedInPass = 0;
                    for (var po2 = 0; po2 < probeOrder.length && probeIdx.length < (pass === 0 ? 10 : 4); po2++) {
                        var pi = probeOrder[po2].i;
                        var ps = rawList[pi];
                        if (!ps || !ps.url) continue;
                        var pu = String(ps.url).trim();
                        if (probeSeenUrl[pu] || isBlockedStreamUrl(pu)) continue;
                        var plk = playerKey(pu, cleanSource(String(ps.title || ""), cleanName(String(ps.name || "").trim()), String(ps.name || "").trim()), quickLangKey(ps));
                        if (probeLangSeen[plk]) continue;
                        probeSeenUrl[pu] = 1;
                        probeLangSeen[plk] = 1;
                        probeIdx.push(pi);
                        addedInPass++;
                    }
                    if (!addedInPass) break;
                }
                if (!probeIdx.length) return [];
                var tasks = [];
                for (var ti = 0; ti < probeIdx.length; ti++) {
                    var candS = rawList[probeIdx[ti]];
                    tasks.push(isHlsCandidate(String(candS.url || "").trim(), candS.title) ? probeHlsStream(candS) : probeDirectStream(candS));
                }
                return Promise.all(tasks).then(function(expanded) {
                    var merged = [];
                    for (var ei = 0; ei < expanded.length; ei++) {
                        var arr = expanded[ei] || [];
                        for (var ej = 0; ej < arr.length; ej++) merged.push(arr[ej]);
                    }
                    if (!merged.length) return [];
                    var allowExtSub = typeof __extSub === "boolean" ? __extSub : false;
                    var isTrOriginal = (typeof __wantIsTr === "boolean" && __wantIsTr) || (typeof __wantLang === "string" && __wantLang.toLowerCase() === "tr") || (typeof __scope === "string" && __scope === "tr");
                    var isLiveNow = /^bb-/.test(String(id || "")) || (typeof __isLiveReq === "boolean" && __isLiveReq);

                    function needsAutoTrFor(st) {
                        if (!st || !allowExtSub || isTrOriginal || isLiveNow) return false;
                        if (st._hasHlsTrSub || hasTrSub(st.subtitles)) return false;
                        var shay = String(st.title || "") + " " + String(st.name || "") + " " + String(st.quality || "") + " " + String(st.language || "");
                        if (isTurkishDub(shay) || !!st.dualAudio) return false;
                        return true;
                    }

                    function needsTrVodSubFor(st) {
                        if (!st || !isTrOriginal || isLiveNow) return false;
                        if (st._hasHlsTrSub || hasTrSub(st.subtitles)) return false;
                        return (Number(st._durSec) || 0) >= 180;
                    }

                    function isIpLockedRef(u) {
                        return new RegExp("^https?:\\/\\/(?:[^/]*\\.)?(?:vixcloud\\.cc|vix-content\\.net|punkflix\\.net)(?:\\/|:|\\?|$)", "i").test(String(u || ""));
                    }

                    function pickRefSubUrl(st) {
                        if (!st) return "";
                        var best = "";
                        if (Array.isArray(st.subtitles)) {
                            for (var si = 0; si < st.subtitles.length; si++) {
                                var sub = st.subtitles[si];
                                if (!sub || !sub.url || isTrSubObj(sub)) continue;
                                var u = String(sub.url).trim();
                                if (!/^https?:\/\//i.test(u) || isIpLockedRef(u)) continue;
                                var lg = String(sub.language || sub.lang || "").toLowerCase();
                                if (/^(?:en|eng|english)/.test(lg)) return u;
                                if (!best) best = u;
                            }
                        }
                        var hlsRef = String(st._refSubUrl || "");
                        return best || (hlsRef && !isIpLockedRef(hlsRef) ? hlsRef : "");
                    }
                    var subPromises = {};
                    var neededIdx = [];
                    for (var mi = 0; mi < merged.length; mi++) {
                        var isExtM = needsAutoTrFor(merged[mi]);
                        var isTrVodM = !isExtM && needsTrVodSubFor(merged[mi]);
                        if (!isExtM && !isTrVodM) continue;
                        var durM = Number(merged[mi]._durSec) || 0;
                        var introM = Number(merged[mi]._introSec) || 0;
                        var refM = isExtM ? pickRefSubUrl(merged[mi]) : "";
                        var durBucket = durM >= 180 ? Math.round(durM / 15) * 15 : 0;
                        var sk = (isTrVodM ? "trvod|" : "ext|") + durBucket + "|" + refM + "|" + (refM ? 0 : introM);
                        if (!subPromises[sk]) subPromises[sk] = fetchAutoTrSubs(durM, refM, introM, isTrVodM);
                        neededIdx.push({
                            idx: mi,
                            key: sk
                        });
                    }
                    if (!neededIdx.length) return finalize(merged);
                    var keys = Object.keys(subPromises);
                    return Promise.all(keys.map(function(k) {
                        return subPromises[k];
                    })).then(function(results) {
                        var byKey = {};
                        for (var ki = 0; ki < keys.length; ki++) byKey[keys[ki]] = results[ki] || [];
                        for (var ni = 0; ni < neededIdx.length; ni++) {
                            var ai = neededIdx[ni].idx;
                            var autoTr = byKey[neededIdx[ni].key] || [];
                            if (autoTr.length) {
                                var baseSubs = Array.isArray(merged[ai].subtitles) ? merged[ai].subtitles : [];
                                merged[ai] = cloneStream(merged[ai], {
                                    subtitles: sortAndDedupeSubs(baseSubs.concat(autoTr))
                                });
                            }
                        }
                        return finalize(merged);
                    });
                });
            }).catch(function() {
                return [];
            });
        } catch (e) {
            return Promise.resolve([]);
        }
    };
    return typeof __withReqLock === "function" ? __withReqLock(exec) : exec();
};
