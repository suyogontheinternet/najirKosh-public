"""Start the hosted copy: fetch the database and its index from the dataset, then serve the app.

NKP_DATASET names the dataset. NKP_SKIP_DOWNLOAD=1 uses a database already in place (NKP_DB), for testing.
"""
import json
import os
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


def fetch_data():
    from huggingface_hub import snapshot_download
    snapshot_download(os.environ.get("NKP_DATASET", "suyogontheinternet/najirKosh-data"), repo_type="dataset",
                      local_dir=DATA)
    # the index files are tied to the database's file time; a download doesn't keep it, so put it back
    with open(os.path.join(DATA, "manifest.json"), encoding="ascii") as f:
        mtime_ns = json.load(f)["db_mtime_ns"]
    os.utime(os.path.join(DATA, "nkp.sqlite3"), ns=(mtime_ns, mtime_ns))


if __name__ == "__main__":
    if not os.environ.get("NKP_SKIP_DOWNLOAD"):
        fetch_data()
    from waitress import serve

    import app
    from nkp import payload
    threading.Thread(target=payload.finish_in_background, args=(app.helpers(),), daemon=True).start()
    port = int(os.environ.get("PORT", "7860"))
    print("najirKosh serving on port %d" % port, flush=True)
    serve(app.app, host="0.0.0.0", port=port, threads=8)
