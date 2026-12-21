"""镜像同步：只上传变化的文件、删除多余文件（用假的 oss2 模块，不联网）。"""
import hashlib
import sys
import types

import deploy_oss


def test_sync_only_changed(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "index.html").write_text("<html>1</html>", encoding="utf-8")
    (tmp_path / "data" / "latest.json").write_text("{}", encoding="utf-8")
    same = hashlib.md5("<html>1</html>".encode()).hexdigest()

    puts, deletes = [], []

    class Obj:
        def __init__(self, key, etag):
            self.key, self.etag = key, etag

    class Bucket:
        def __init__(self, *a):
            pass

        def put_object(self, key, data, headers):
            puts.append((key, headers["Content-Type"], headers["Cache-Control"]))

        def batch_delete_objects(self, keys):
            deletes.extend(keys)

    fake = types.SimpleNamespace(
        Auth=lambda *a: None,
        Bucket=Bucket,
        ObjectIterator=lambda b: [Obj("index.html", f'"{same.upper()}"'), Obj("old.js", '"x"')],
    )
    monkeypatch.setitem(sys.modules, "oss2", fake)
    monkeypatch.setattr(deploy_oss, "DOCS", tmp_path)
    for k in ["ALIYUN_OSS_AK_ID", "ALIYUN_OSS_AK_SECRET", "ALIYUN_OSS_BUCKET", "ALIYUN_OSS_ENDPOINT"]:
        monkeypatch.setenv(k, "x")

    assert deploy_oss.main() == 0
    assert puts == [("data/latest.json", "application/json; charset=utf-8", "public, max-age=300")]
    assert deletes == ["old.js"]


def test_skip_without_config(monkeypatch):
    monkeypatch.delenv("ALIYUN_OSS_AK_ID", raising=False)
    assert deploy_oss.main() == 0


def test_delete_in_batches(tmp_path, monkeypatch):
    calls = []

    class Obj:
        def __init__(self, key):
            self.key, self.etag = key, '"x"'

    class Bucket:
        def __init__(self, *a):
            pass

        def batch_delete_objects(self, keys):
            calls.append(len(keys))

    fake = types.SimpleNamespace(Auth=lambda *a: None, Bucket=Bucket,
                                 ObjectIterator=lambda b: [Obj(f"old{i}") for i in range(2500)])
    monkeypatch.setitem(sys.modules, "oss2", fake)
    monkeypatch.setattr(deploy_oss, "DOCS", tmp_path)
    for k in ["ALIYUN_OSS_AK_ID", "ALIYUN_OSS_AK_SECRET", "ALIYUN_OSS_BUCKET", "ALIYUN_OSS_ENDPOINT"]:
        monkeypatch.setenv(k, "x")
    deploy_oss.main()
    assert calls == [1000, 1000, 500]
