#!/usr/bin/env python3
"""
برنامهٔ ساخت تصویر از روی متن (Text -> Image)
فقط به Python 3.8+ نیاز دارد (کتابخانهٔ اضافه لازم نیست).

سرویس‌ها (متغیر محیطی PROVIDER):
  pollinations  (پیش‌فرض)  رایگان؛ کلید اختیاری: POLLINATIONS_API_KEY
  openai                   پولی؛ کلید لازم: OPENAI_API_KEY

اجرا:
  python text2image.py                      -> رابط وب روی http://127.0.0.1:8000
  python text2image.py "a cat astronaut"    -> ساخت مستقیم از خط فرمان

نکته: اگر اینترنت شما به VPN/پروکسی نیاز دارد، متغیر HTTPS_PROXY را تنظیم کنید
(مثلاً  set HTTPS_PROXY=http://127.0.0.1:10809 ). تصاویر در پوشهٔ output ذخیره می‌شوند.
"""
import base64, json, os, sys, time, traceback
import urllib.request, urllib.error, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROVIDER = os.environ.get("PROVIDER", "pollinations").lower()
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUT_DIR, exist_ok=True)
UA = "Mozilla/5.0 (text2image-script)"


def _open(req, timeout):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            raw = e.read().decode("utf-8", "replace")
            try:
                detail = json.loads(raw)["error"]["message"]
            except Exception:
                detail = raw[:200]
        except Exception:
            pass
        raise RuntimeError("خطای سرویس (HTTP %s): %s" % (e.code, detail or e.reason))
    except urllib.error.URLError as e:
        raise RuntimeError(
            "اتصال به سرویس برقرار نشد (%s). اگر در ایران هستید احتمالاً به VPN/پروکسی "
            "نیاز دارید؛ HTTPS_PROXY را تنظیم کنید." % e.reason)


def gen_openai(prompt, w, h):
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY تنظیم نشده است.")
    size = "%dx%d" % (w, h)
    body = json.dumps({"model": os.environ.get("IMAGE_MODEL", "gpt-image-1"),
                       "prompt": prompt, "size": size, "n": 1}).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/images/generations", data=body,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "User-Agent": UA})
    with _open(req, 180) as r:
        item = json.load(r)["data"][0]
    if "b64_json" in item:
        return base64.b64decode(item["b64_json"])
    with _open(urllib.request.Request(item["url"], headers={"User-Agent": UA}), 60) as r:
        return r.read()


def gen_pollinations(prompt, w, h):
    key = os.environ.get("POLLINATIONS_API_KEY")
    q = urllib.parse.urlencode({"width": w, "height": h, "model": "flux",
                                "nologo": "true", "seed": int(time.time()) % 100000})
    p = urllib.parse.quote(prompt)
    headers = {"User-Agent": UA}
    if key:
        url = "https://gen.pollinations.ai/image/%s?%s" % (p, q)
        headers["Authorization"] = "Bearer " + key
    else:
        url = "https://image.pollinations.ai/prompt/%s?%s" % (p, q)
    with _open(urllib.request.Request(url, headers=headers), 180) as r:
        data = r.read()
        ctype = r.headers.get("Content-Type", "")
    if not ctype.startswith("image/"):
        raise RuntimeError("پاسخ سرویس تصویر نبود: " + data[:200].decode("utf-8", "replace"))
    return data


def generate(prompt, w=1024, h=1024):
    fn = gen_openai if PROVIDER == "openai" else gen_pollinations
    img = fn(prompt, w, h)
    ext = "jpg" if img[:3] == b"\xff\xd8\xff" else "png"
    path = os.path.join(OUT_DIR, "img-%d.%s" % (int(time.time() * 1000), ext))
    with open(path, "wb") as f:
        f.write(img)
    return path


PAGE = """<!DOCTYPE html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>تصویر از متن</title>
<style>
body{font:16px system-ui,Tahoma;max-width:720px;margin:30px auto;padding:0 16px;background:#f6f4ef;color:#1d1d22}
textarea,select,button{font:inherit;width:100%;padding:10px;margin:6px 0;border-radius:10px;border:1px solid #ccc;box-sizing:border-box}
button{background:#5b4bdb;color:#fff;border:0;cursor:pointer}button:disabled{opacity:.6}
img{max-width:100%;border-radius:12px;margin-top:14px}#err{color:#c0392b;white-space:pre-wrap}
</style>
<h2>ساخت تصویر از متن</h2>
<textarea id="p" rows="4" placeholder="تصویر مورد نظر را توصیف کنید... (انگلیسی معمولاً نتیجهٔ بهتری می‌دهد)"></textarea>
<select id="s"><option>1024x1024</option><option>1280x720</option><option>720x1280</option></select>
<button id="b">بساز</button><div id="err"></div><div id="o"></div>
<script>
const $=id=>document.getElementById(id);
$("b").onclick=async()=>{
  $("err").textContent="";$("o").innerHTML="";$("b").disabled=true;$("b").textContent="در حال ساخت (تا ۲ دقیقه)...";
  try{
    const r=await fetch("/gen",{method:"POST",body:JSON.stringify({prompt:$("p").value,size:$("s").value})});
    const j=await r.json();if(!r.ok)throw new Error(j.error);
    $("o").innerHTML='<img src="'+j.url+'"><p><a href="'+j.url+'" download>دانلود تصویر</a></p>';
  }catch(e){
    $("err").textContent=(e instanceof TypeError)
      ? "به برنامهٔ محلی وصل نشد. مطمئن شو پنجرهٔ ترمینال با python text2image.py هنوز باز و در حال اجراست و این صفحه را از آدرس http://127.0.0.1:8000 باز کرده‌ای."
      : e.message;
  }
  $("b").disabled=false;$("b").textContent="بساز";
};
</script></html>"""


class H(BaseHTTPRequestHandler):
    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            self._send(200, "text/html; charset=utf-8", PAGE.encode())
        elif path.startswith("/output/"):
            fp = os.path.join(OUT_DIR, os.path.basename(path))
            if os.path.isfile(fp):
                ct = "image/jpeg" if fp.endswith(".jpg") else "image/png"
                with open(fp, "rb") as f:
                    self._send(200, ct, f.read())
            else:
                self._send(404, "text/plain", b"not found")
        else:
            self._send(404, "text/plain", b"not found")

    def do_POST(self):
        if self.path != "/gen":
            return self._send(404, "text/plain", b"not found")
        try:
            n = int(self.headers.get("Content-Length", 0))
            d = json.loads(self.rfile.read(n))
            prompt = (d.get("prompt") or "").strip()
            if not prompt:
                raise RuntimeError("متن خالی است.")
            w, h = [int(x) for x in str(d.get("size", "1024x1024")).split("x")]
            path = generate(prompt, w, h)
            out = {"url": "/output/" + os.path.basename(path)}
            self._send(200, "application/json", json.dumps(out).encode())
        except Exception as e:
            traceback.print_exc()
            self._send(500, "application/json",
                       json.dumps({"error": str(e)}, ensure_ascii=False).encode())

    def log_message(self, fmt, *a):
        print("[%s]" % self.log_date_time_string(), fmt % a)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        try:
            print("ذخیره شد:", generate(" ".join(sys.argv[1:])))
        except Exception as e:
            sys.exit("خطا: %s" % e)
    else:
        print("سرویس:", PROVIDER)
        print("در مرورگر باز کنید: http://127.0.0.1:8000   (خروج: Ctrl+C)")
        ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
