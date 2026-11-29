"""CLI.

Bước 1:   uv run fnbseg collect --chain kfc --max-branches 3 --max-reviews 50
          (= discover nếu thiếu -> reviews -> clean; từng bước riêng: discover / reviews / clean)
Bước 2-4: uv run fnbseg build --chain kfc
Kiểm tra: uv run fnbseg status | uv run fnbseg extract-eval --chain kfc
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from .config import DEFAULT_CONFIG, PROJECT_ROOT, Config, load_config
from .scrape.storage import Paths

log = logging.getLogger("fnbseg")


def _confirm(msg: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(f"{msg}\nKhông có terminal để xác nhận; thêm --yes nếu chắc chắn.")
        return False
    return input(f"{msg} Tiếp tục? [y/N] ").strip().lower() in ("y", "yes")


def cmd_discover(cfg: Config, paths: Paths, args) -> None:
    from .scrape.branches import build_discover_input, discover, estimate_discover_cost
    from .scrape.storage import write_branches

    chains = cfg.resolve_chains(args.chain)
    total = sum(estimate_discover_cost(cfg, c) for c in chains)
    for c in chains:
        print(f"[{c.key}] input actor {cfg.places_actor}:")
        print(json.dumps(build_discover_input(cfg, c), ensure_ascii=False, indent=2))
    print(f"Ước lượng chi phí tối đa: ~${total:.2f}")
    if args.dry_run or not _confirm(f"Sẽ tìm chi nhánh cho {len(chains)} chuỗi.", args.yes):
        return

    from .scrape.apify_runner import ApifyRunner

    runner = ApifyRunner()
    for c in chains:
        df = discover(cfg, c, runner)
        out = write_branches(paths, c.key, df)
        print(f"[{c.key}] {len(df)} chi nhánh -> {out}")


def cmd_reviews(cfg: Config, paths: Paths, args) -> None:
    from .scrape.reviews import build_reviews_input, plan_reviews, scrape_reviews
    from .scrape.sanitize import get_salt

    pool = None
    budget = args.budget_usd
    max_batch = cfg.max_batch_usd
    if (args.cluster and budget is None) or not args.dry_run:
        from .scrape.apify_runner import TokenPool

        pool = TokenPool.from_env()
        balances = pool.balances()
        print("Credit còn lại:", ", ".join(f"{k} ${v:.2f}" for k, v in balances.items()))
        if budget is None and args.cluster:
            budget = pool.total_remaining()
        max_batch = min(max_batch, pool.max_single_remaining())
    center = tuple(float(x) for x in args.center.split(",")) if args.center else None

    plans = [
        plan_reviews(cfg, c, paths, max_branches=args.max_branches, max_reviews=args.max_reviews,
                     rescrape=args.rescrape, place_ids=args.place_id, full=args.full or args.cluster,
                     cluster_budget_usd=budget if args.cluster else None, center=center,
                     max_batch_usd=max_batch)
        for c in cfg.resolve_chains(args.chain)
    ]
    for p in plans:
        cap = "toàn bộ" if p.max_reviews is None else f"tối đa {p.max_reviews}"
        print(f"[{p.chain.key}] {len(p.places)} chi nhánh sẽ cào (bỏ qua: {p.skipped_done} đã cào, "
              f"{p.skipped_closed} đóng cửa), {cap} review/chi nhánh, "
              f"~{p.est_reviews} review, {p.n_batches} lô, ~${p.est_cost_usd:.2f}")
        if args.cluster and len(p.places):
            cols = ["name", "district", "est_reviews", "distance_km"]
            print(p.places[cols].to_string(index=False))
    total_cost = sum(p.est_cost_usd for p in plans)
    limit = budget if budget is not None else cfg.max_cost_usd
    print(f"Tổng ước lượng: ~${total_cost:.2f} (trần: ${limit:.2f})")

    if plans and plans[0].batches:
        first = plans[0].batches[0]
        sample = build_reviews_input(cfg, first, plans[0].max_reviews or 0, args.since or cfg.reviews_start_date)
        print("Input mẫu (lô đầu; maxReviews ở chế độ toàn bộ được tính theo từng lô):")
        print(json.dumps(sample, ensure_ascii=False, indent=2))

    if args.dry_run or not any(len(p.places) for p in plans):
        return
    if total_cost > limit and not args.yes:
        raise SystemExit("Ước lượng vượt trần. Giảm --max-branches/--max-reviews, đặt --budget-usd hoặc thêm --yes.")
    salt = get_salt()  # kiểm tra trước khi tốn tiền gọi actor
    if not _confirm("Bắt đầu cào review.", args.yes):
        return

    for p in plans:
        if len(p.places):
            totals = scrape_reviews(cfg, p, pool, paths, salt=salt, start_date=args.since,
                                    keep_remote=args.keep_remote)
            print(f"[{p.chain.key}] xong: {totals}")
    print("Credit còn lại:", pool.balances())


def cmd_clean(cfg: Config, paths: Paths, args) -> None:
    from .scrape.clean import clean_reviews
    from .scrape.storage import read_all_sanitized

    df, stats = clean_reviews(read_all_sanitized(paths), cfg.min_words)
    paths.clean.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(paths.clean, index=False)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"-> {paths.clean}")


def cmd_status(cfg: Config, paths: Paths, args) -> None:
    import pandas as pd

    from .scrape.storage import read_manifest

    manifest = read_manifest(paths)
    for c in cfg.chains.values():
        bp = paths.branches(c.key)
        n_br = len(pd.read_csv(bp, encoding="utf-8-sig")) if bp.exists() else 0
        done = {e["place_id"] for e in manifest if e["chain"] == c.key and e["status"] == "SUCCEEDED"}
        n_rev = sum(e["n_reviews"] for e in manifest if e["chain"] == c.key)
        print(f"{c.key:10s} chi nhánh: {n_br:4d} | đã cào: {len(done):4d} | review nhận về: {n_rev}")
    if paths.clean.exists():
        df = pd.read_parquet(paths.clean, columns=["chain", "reviewer_hash"])
        print(f"reviews_clean: {len(df)} review, {df['reviewer_hash'].nunique()} khách")


def cmd_collect(cfg: Config, paths: Paths, args) -> None:
    """Bước 1 trọn gói: discover (chuỗi chưa có danh sách chi nhánh) -> reviews -> clean."""
    chains = cfg.resolve_chains(args.chain)
    need = [c.key for c in chains if args.rediscover or not paths.branches(c.key).exists()]
    if need:
        print(f"== discover: {', '.join(need)}")
        cmd_discover(cfg, paths, argparse.Namespace(**{**vars(args), "chain": need}))
    ready = [c.key for c in chains if paths.branches(c.key).exists()]
    if not ready:
        print("Chưa chuỗi nào có danh sách chi nhánh; dừng.")
        return
    print(f"== reviews: {', '.join(ready)}")
    cmd_reviews(cfg, paths, argparse.Namespace(**{**vars(args), "chain": ready}))
    if not args.dry_run:
        print("== clean")
        cmd_clean(cfg, paths, args)


def cmd_build(cfg: Config, paths: Paths, args) -> None:
    from .build import build_features
    from .menu import load_feature_config

    fcfg = load_feature_config()
    for chain in args.chain:
        stats = build_features(chain, paths.root, fcfg)
        print(f"[{chain}]")
        print(json.dumps(stats, ensure_ascii=False, indent=2))


def cmd_extract_eval(cfg: Config, paths: Paths, args) -> None:
    import pandas as pd

    from .extract import score_eval

    path = args.labels or paths.root / "eval" / f"{args.chain}_extraction_sample.csv"
    print(json.dumps(score_eval(pd.read_csv(path, encoding="utf-8-sig")), ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="fnbseg", description="Phân khúc khách hàng từ review Google Maps")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "data")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def chain_arg(p):
        p.add_argument("--chain", nargs="+", default=["all"], help="kfc lotteria jollibee | all")

    d = sub.add_parser("discover", help="Tìm chi nhánh của chuỗi trong khu vực")
    chain_arg(d)
    d.add_argument("--dry-run", action="store_true", help="Chỉ in input + ước lượng, không gọi Apify")
    d.add_argument("--yes", action="store_true", help="Không hỏi xác nhận")

    def review_args(p):
        p.add_argument("--max-branches", type=int, help="Chỉ cào N chi nhánh nhiều review nhất (chạy thử)")
        p.add_argument("--max-reviews", type=int, help="Ghi đè số review tối đa mỗi chi nhánh")
        p.add_argument("--since", help="Chỉ lấy review mới hơn ngày này (YYYY-MM-DD)")
        p.add_argument("--place-id", nargs="+", help="Chỉ cào các place ID này")
        p.add_argument("--rescrape", action="store_true", help="Cào lại cả chi nhánh đã cào")
        p.add_argument("--keep-remote", action="store_true", help="Không xóa dataset trên Apify sau khi tải")
        p.add_argument("--full", action="store_true", help="Lấy toàn bộ review của mỗi chi nhánh")
        p.add_argument("--cluster", action="store_true",
                       help="Chọn cụm chi nhánh gần nhau vừa ngân sách, lấy toàn bộ review (tăng khách trùng)")
        p.add_argument("--center", help="Tâm cụm 'lat,lng' (mặc định tự tìm cụm dày nhất)")
        p.add_argument("--budget-usd", type=float, help="Ngân sách; mặc định với --cluster = tổng credit các token")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--yes", action="store_true")

    r = sub.add_parser("reviews", help="Cào review cho các chi nhánh đã tìm")
    chain_arg(r)
    review_args(r)

    sub.add_parser("clean", help="Gộp, bỏ trùng, chuẩn hóa -> data/processed/reviews_clean.parquet")

    c = sub.add_parser("collect", help="Bước 1 trọn gói: discover (nếu thiếu) -> reviews -> clean")
    chain_arg(c)
    review_args(c)
    c.add_argument("--rediscover", action="store_true", help="Tìm lại chi nhánh dù đã có file")

    sub.add_parser("status", help="Xem tiến độ")

    b = sub.add_parser("build", help="Bước 2-4: vector món, tách món, vector khách")
    b.add_argument("--chain", nargs="+", default=["kfc"], help="Chuỗi đã có menu trong config/menus/")

    e = sub.add_parser("extract-eval", help="Chấm độ chính xác tách món trên file đã gán nhãn tay")
    e.add_argument("--chain", default="kfc")
    e.add_argument("--labels", type=Path, help="Mặc định data/eval/{chain}_extraction_sample.csv")
    return ap


def main(argv: list[str] | None = None) -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    load_dotenv(PROJECT_ROOT / ".env")
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cfg = load_config(args.config)
    paths = Paths(args.data_dir)
    commands = {"discover": cmd_discover, "reviews": cmd_reviews, "clean": cmd_clean, "collect": cmd_collect,
                "status": cmd_status, "build": cmd_build, "extract-eval": cmd_extract_eval}
    commands[args.cmd](cfg, paths, args)


if __name__ == "__main__":
    main()
