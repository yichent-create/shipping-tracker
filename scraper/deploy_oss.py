"""把 docs/ 同步到阿里云 OSS（香港区域）镜像。只上传内容有变化的文件。

需要的环境变量（放在 GitHub Secrets，不写进代码）：
  ALIYUN_OSS_AK_ID / ALIYUN_OSS_AK_SECRET  仅对该存储空间有写权限的 RAM 子账号密钥
  ALIYUN_OSS_BUCKET                        存储空间名
  ALIYUN_OSS_ENDPOINT                      例如 https://oss-cn-hongkong.aliyuncs.com
未配置时直接跳过。

注意：同步会删除存储空间中所有不在 docs/ 里的文件，该存储空间只能用于本镜像；
OSS 访问日志不要投递到同一个存储空间。
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"

CACHE = {  # 数据文件短缓存，静态资源长一些
    "data/": "public, max-age=300",
    "vendor/": "public, max-age=86400",
}


def content_type(p: Path) -> str:
    if p.suffix == ".js":
        return "application/javascript; charset=utf-8"
    if p.suffix == ".json":
        return "application/json; charset=utf-8"
    t, _ = mimetypes.guess_type(p.name)
    if t and t.startswith("text/"):
        return t + "; charset=utf-8"
    return t or "application/octet-stream"


def cache_control(key: str) -> str:
    for prefix, v in CACHE.items():
        if key.startswith(prefix):
            return v
    return "public, max-age=600"


def main() -> int:
    need = ["ALIYUN_OSS_AK_ID", "ALIYUN_OSS_AK_SECRET", "ALIYUN_OSS_BUCKET", "ALIYUN_OSS_ENDPOINT"]
    if not all(os.environ.get(k) for k in need):
        print("未配置阿里云 OSS，跳过镜像同步")
        return 0
    import oss2

    auth = oss2.Auth(os.environ["ALIYUN_OSS_AK_ID"], os.environ["ALIYUN_OSS_AK_SECRET"])
    bucket = oss2.Bucket(auth, os.environ["ALIYUN_OSS_ENDPOINT"], os.environ["ALIYUN_OSS_BUCKET"])

    remote = {}
    for obj in oss2.ObjectIterator(bucket):
        remote[obj.key] = obj.etag.strip('"').lower()

    local = {}
    for p in sorted(DOCS.rglob("*")):
        if p.is_file():
            local[p.relative_to(DOCS).as_posix()] = p

    uploaded = 0
    for key, p in local.items():
        data = p.read_bytes()
        if remote.get(key) == hashlib.md5(data).hexdigest():
            continue
        bucket.put_object(key, data, headers={"Content-Type": content_type(p), "Cache-Control": cache_control(key)})
        uploaded += 1
    stale = [k for k in remote if k not in local]
    for i in range(0, len(stale), 1000):  # 接口每次最多删除 1000 个
        bucket.batch_delete_objects(stale[i:i + 1000])
    print(f"镜像同步完成：上传 {uploaded} 个，删除 {len(stale)} 个，共 {len(local)} 个文件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
