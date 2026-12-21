"""图片代理：解决图站防盗链导致的参考图片无法显示问题。

不同图站的防盗链策略互相矛盾，浏览器无法同时满足：
- 例如下厨房（chuimg.com）：允许空 Referer 或同站 Referer，但带本站（localhost）Referer 会返回 403；
- 例如美食天下（meishitx.com）：Referer 为空时直接返回 403，带任意 Referer 才返回 200。

因此由后端代理抓取：优先带图片自身站点的 Referer，失败再尝试空 Referer / 本机代理转发，
成功后把图片字节回传给前端。同时限制只能访问公网地址，避免被当作 SSRF 跳板。
"""

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

router = APIRouter()

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10MB 上限，防止超大文件
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
LOCAL_PROXY = "http://127.0.0.1:7890"


def _ensure_public_url(url: str) -> None:
    """只允许 http/https 且解析到公网 IP，防止 SSRF 访问内网。"""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=400, detail="无效的图片地址")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise HTTPException(status_code=404, detail="图片域名无法解析")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            not ip.is_global
            or ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            raise HTTPException(status_code=400, detail="不允许访问该图片地址")


def _download(url: str, referer: str | None, proxies: dict | None) -> tuple[bytes, str] | None:
    """尝试下载图片，仅接受 2xx 且 Content-Type 为 image/* 的响应。"""
    session = requests.Session()
    session.trust_env = False  # 不读取环境代理，由参数显式控制
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
    }
    if referer:
        headers["Referer"] = referer

    try:
        current = url
        response = None
        # 手动跟随重定向，并在每一跳都校验目标地址
        for _ in range(4):
            _ensure_public_url(current)
            response = session.get(
                current,
                headers=headers,
                stream=True,
                allow_redirects=False,
                timeout=(6, 15),
                proxies=proxies,
            )
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                response.close()
                if not location:
                    return None
                current = urljoin(current, location)
                continue
            break

        if response is None:
            return None
        with response:
            content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            if response.status_code != 200 or not content_type.startswith("image/"):
                return None
            data = bytearray()
            for chunk in response.iter_content(64 * 1024):
                data.extend(chunk)
                if len(data) > MAX_IMAGE_BYTES:
                    return None
            if not data:
                return None
            return bytes(data), content_type
    except HTTPException:
        raise
    except requests.RequestException:
        return None
    finally:
        session.close()


@router.get("/image/proxy")
def proxy_image(url: str = Query(..., description="要代理的图片地址")):
    """代理加载远程图片，自动适配不同图站的防盗链策略。"""
    _ensure_public_url(url)
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}/"

    attempts = [
        # 首选：带图片自身站点的 Referer（美食天下等要求非空 Referer）
        (origin, {"http": None, "https": None}),
        # 次选：空 Referer（下厨房等拒绝外站 Referer）
        (None, {"http": None, "https": None}),
        # 直连不通时再尝试本机代理
        (origin, {"http": LOCAL_PROXY, "https": LOCAL_PROXY}),
        (None, {"http": LOCAL_PROXY, "https": LOCAL_PROXY}),
    ]

    for referer, proxies in attempts:
        result = _download(url, referer, proxies)
        if result:
            data, content_type = result
            return Response(
                content=data,
                media_type=content_type,
                headers={
                    "Cache-Control": "public, max-age=86400",
                    "X-Image-Proxy": "hit",
                },
            )

    raise HTTPException(status_code=404, detail="图片加载失败")
