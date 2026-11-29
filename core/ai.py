"""Gemini hanya menerima agregat periode dan percakapan dari halaman Analisis AI."""
import json
import os

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
SYSTEM = ("Jawab dengan teks biasa yang singkat dalam bahasa Indonesia berdasarkan agregat visual Melek id pada periode terpilih. "
          "Bedakan indikasi visual dari diagnosis dan kamera aktif dari jeda. Sebutkan keterbatasan "
          "cakupan data lama. Jangan menyimpulkan tingkat kesehatan atau fokus dari hitungan kejadian.")
INSIGHT_PROMPT = "Ringkas data periode ini. Sebutkan interval dengan kejadian terbanyak beserta durasi pemantauannya jika diketahui."


def ask(messages, report):
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return {"ok": False, "text": "API key belum diisi. Isi GEMINI_API_KEY di .env untuk memakai Analisis AI."}
    aggregate = {k: report[k] for k in ("label", "tipe", "interval", "totals", "seconds", "monitored", "legacy", "insight")}
    aggregate["interval_tercatat"] = [b for b in report["bins"] if b["monitored"] or b["total"]]
    body = {"systemInstruction": {"parts": [{"text": SYSTEM + "\n" + json.dumps(aggregate, ensure_ascii=False)}]},
            "contents": [{"role": m["role"], "parts": [{"text": m["text"]}]} for m in messages]}
    try:
        r = requests.post(URL.format(model=os.getenv("GEMINI_MODEL") or DEFAULT_MODEL),
                          headers={"x-goog-api-key": key}, json=body, timeout=(5, 40))
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        answer = "\n".join(p["text"] for p in parts if p.get("text") and not p.get("thought"))
        if answer:
            return {"ok": True, "text": answer}
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        pass
    return {"ok": False, "text": "Gemini belum dapat menjawab. Periksa koneksi, model, atau kuota. Ringkasan lokal tetap tersedia."}
