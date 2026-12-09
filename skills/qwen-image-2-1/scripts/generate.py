#!/usr/bin/env python3
"""Qwen-Image-2.1 OpenAI-compatible image generation & editing CLI.

Zero external dependencies (Python 3.10+ stdlib only).
Designed for AI agents calling a remote OpenAI-compatible endpoint
(e.g. over Tailscale or LAN) with minimal flags.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

DEFAULT_MODEL = "qwen-image-2.1-turbo"
DEFAULT_TIMEOUT = 1800
CONFIG_PATH = Path.home() / ".config" / "qwen-image-2.1" / "config.json"

# Multiples of 32 across three resolution tiers.
# "2k" matches the official Qwen-Image-2.1 native aspect ratio table.
RATIO_PRESETS: dict[str, dict[str, str]] = {
    "fast": {
        "1:1": "768x768",
        "4:3": "896x672",
        "3:4": "672x896",
        "3:2": "960x640",
        "2:3": "640x960",
        "16:9": "1024x576",
        "9:16": "576x1024",
    },
    "standard": {
        "1:1": "1024x1024",
        "4:3": "1152x864",
        "3:4": "864x1152",
        "3:2": "1248x832",
        "2:3": "832x1248",
        "16:9": "1344x768",
        "9:16": "768x1344",
    },
    "2k": {
        "1:1": "2048x2048",
        "4:3": "2400x1792",
        "3:4": "1792x2400",
        "3:2": "2528x1696",
        "2:3": "1696x2528",
        "16:9": "2752x1536",
        "9:16": "1536x2752",
    },
}


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.is_file():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Warning: failed to parse {CONFIG_PATH}: {exc}", file=sys.stderr)
        return {}


def normalize_root_url(raw: str) -> str:
    url = raw.strip().rstrip("/")
    if url.endswith("/v1"):
        url = url[:-3].rstrip("/")
    return url


def resolve_setting(
    cli_val: str | None, env_names: tuple[str, ...], cfg: dict[str, Any], cfg_key: str, default: str = ""
) -> str:
    if cli_val:
        return cli_val.strip()
    for name in env_names:
        val = os.environ.get(name, "").strip()
        if val:
            return val
    val = cfg.get(cfg_key)
    if isinstance(val, str) and val.strip():
        return val.strip()
    return default


def apply_transparent_wrapper(prompt: str) -> str:
    clean = prompt.strip()
    lower = clean.lower()
    if "rgba image with transparency" not in lower:
        return (
            f"This is an RGBA image with transparency. {clean.rstrip('.')}. "
            "The image has alpha channel and the background is transparent."
        )
    return clean


def build_headers(api_key: str, content_type: str | None = None) -> dict[str, str]:
    headers: dict[str, str] = {"Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = content_type
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def http_request(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> bytes:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body[:1000]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Connection failed to {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError(f"Request timed out after {timeout}s: {url}") from exc


def encode_multipart(
    fields: list[tuple[str, str]],
    files: list[tuple[str, Path]],
) -> tuple[bytes, str]:
    boundary = f"----QwenImageBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []

    for name, value in fields:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        chunks.append(value.encode("utf-8"))
        chunks.append(b"\r\n")

    for field_name, file_path in files:
        if not file_path.is_file():
            raise RuntimeError(f"Input file not found: {file_path}")
        ctype = mimetypes.guess_type(str(file_path))[0] or "image/png"
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{file_path.name}"\r\n'.encode("utf-8")
        )
        chunks.append(f"Content-Type: {ctype}\r\n\r\n".encode("utf-8"))
        chunks.append(file_path.read_bytes())
        chunks.append(b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def resolve_size(args: argparse.Namespace, cfg: dict[str, Any], is_edit: bool) -> str | None:
    if args.size:
        return args.size.strip().lower()
    if args.ratio:
        return RATIO_PRESETS[args.resolution][args.ratio]
    if is_edit:
        # Official PE-I2I practice: inherit canvas aspect ratio for edits unless specified
        return None
    cfg_size = cfg.get("default_size")
    if isinstance(cfg_size, str) and cfg_size.strip():
        return cfg_size.strip().lower()
    return RATIO_PRESETS[args.resolution]["1:1"]


def output_paths_for(base_output: str | None, ext: str, count: int) -> list[Path]:
    if base_output:
        p = Path(base_output)
        if p.suffix == "":
            p = p.with_suffix(f".{ext}")
    else:
        ts = time.strftime("%Y%m%d_%H%M%S")
        p = Path.cwd() / f"qwen_image_{ts}.{ext}"

    p.parent.mkdir(parents=True, exist_ok=True)
    if count <= 1:
        return [p]
    return [p.with_name(f"{p.stem}_{idx + 1}{p.suffix}") for idx in range(count)]


def check_health(root_url: str, api_key: str, timeout: int, as_json: bool) -> int:
    headers = build_headers(api_key)
    for path in ("/health", "/v1/models"):
        url = f"{root_url}{path}"
        try:
            raw = http_request(url, headers=headers, timeout=min(timeout, 15))
            parsed = json.loads(raw.decode("utf-8"))
            if as_json:
                print(json.dumps({"endpoint": url, "response": parsed}, ensure_ascii=False))
            else:
                print(f"OK ({url})")
                print(json.dumps(parsed, ensure_ascii=False, indent=2))
            return 0
        except Exception as exc:
            last_err = exc
    print(f"Error: endpoint check failed: {last_err}", file=sys.stderr)
    return 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate or edit images via a Qwen-Image-2.1 OpenAI-compatible API."
    )
    parser.add_argument("-p", "--prompt", help="Prompt text (English declarative prose recommended)")
    parser.add_argument("-o", "--output", help="Output file path (default: ./qwen_image_2_1_<timestamp>.<ext>)")
    parser.add_argument(
        "-i",
        "--image",
        action="append",
        default=[],
        help="Input reference image for editing (repeatable, up to 10; order maps to <image1>, <image2>, ...)",
    )
    parser.add_argument("--mask", help="Optional mask image path for editing")
    parser.add_argument("--base-url", help="OpenAI-compatible endpoint URL (e.g. http://<host>:8090/v1)")
    parser.add_argument("--api-key", help="Optional Bearer API key")
    parser.add_argument("--model", help=f"Model ID (default: {DEFAULT_MODEL})")
    parser.add_argument("--size", help="Explicit WxH size (multiples of 32, e.g. 1024x1024)")
    parser.add_argument(
        "--ratio",
        choices=["1:1", "4:3", "3:4", "3:2", "2:3", "16:9", "9:16"],
        help="Aspect ratio preset",
    )
    parser.add_argument(
        "--resolution",
        choices=["fast", "standard", "2k"],
        default="fast",
        help="Resolution tier used with --ratio or default T2I (default: fast / 768px)",
    )
    parser.add_argument(
        "--transparent",
        action="store_true",
        help="Generate/edit transparent RGBA PNG using the official Qwen-Image-2.1 RGBA prompt phrase",
    )
    parser.add_argument("--format", choices=["png", "jpeg", "webp"], default="png", help="Output format")
    parser.add_argument("-n", type=int, default=1, help="Number of images to generate (1-4)")
    parser.add_argument("--steps", type=int, help="Optional inference steps override")
    parser.add_argument("--cfg-scale", type=float, help="Optional CFG scale override")
    parser.add_argument("--seed", type=int, help="Optional seed for reproducibility")
    parser.add_argument("--negative-prompt", help="Optional negative prompt (effective only when CFG > 1)")
    parser.add_argument("--timeout", type=int, help=f"HTTP timeout in seconds (default: {DEFAULT_TIMEOUT})")
    parser.add_argument("--health", action="store_true", help="Check endpoint health/models and exit")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    cfg = load_config()

    base_url_raw = resolve_setting(
        args.base_url,
        ("QWEN_IMAGE_2_1_BASE_URL", "QWEN_IMAGE_BASE_URL", "OPENAI_IMAGE_BASE_URL", "OPENAI_BASE_URL"),
        cfg,
        "base_url",
    )
    if not base_url_raw:
        print(
            "Error: No endpoint URL configured.\n"
            "Set QWEN_IMAGE_2_1_BASE_URL (e.g. export QWEN_IMAGE_2_1_BASE_URL=http://<host>:8090/v1),\n"
            f"pass --base-url, or create {CONFIG_PATH} with {{\"base_url\": \"http://<host>:8090/v1\"}}.",
            file=sys.stderr,
        )
        return 2

    root_url = normalize_root_url(base_url_raw)
    api_key = resolve_setting(
        args.api_key,
        ("QWEN_IMAGE_2_1_API_KEY", "QWEN_IMAGE_API_KEY", "OPENAI_IMAGE_API_KEY", "OPENAI_API_KEY"),
        cfg,
        "api_key",
    )
    model = resolve_setting(
        args.model,
        ("QWEN_IMAGE_2_1_MODEL", "QWEN_IMAGE_MODEL", "OPENAI_IMAGE_MODEL"),
        cfg,
        "model",
        DEFAULT_MODEL,
    )
    timeout = args.timeout or int(cfg.get("timeout", DEFAULT_TIMEOUT))

    if args.health:
        return check_health(root_url, api_key, timeout, args.json)

    if not args.prompt or not args.prompt.strip():
        print("Error: --prompt is required (unless using --health).", file=sys.stderr)
        return 2

    if args.n < 1 or args.n > 4:
        print("Error: -n must be between 1 and 4.", file=sys.stderr)
        return 2

    if len(args.image) > 10:
        print("Error: Qwen-Image-2.1 supports at most 10 reference images.", file=sys.stderr)
        return 2

    out_fmt = "png" if args.transparent else args.format
    ext = "jpg" if out_fmt == "jpeg" else out_fmt
    prompt = apply_transparent_wrapper(args.prompt) if args.transparent else args.prompt.strip()
    is_edit = len(args.image) > 0
    size = resolve_size(args, cfg, is_edit=is_edit)

    t0 = time.monotonic()
    try:
        if is_edit:
            fields: list[tuple[str, str]] = [
                ("model", model),
                ("prompt", prompt),
                ("n", str(args.n)),
                ("output_format", out_fmt),
                ("response_format", "b64_json"),
            ]
            if size:
                fields.append(("size", size))
            if args.transparent:
                fields.append(("background", "transparent"))
            if args.steps is not None:
                fields.append(("steps", str(args.steps)))
            if args.cfg_scale is not None:
                fields.append(("cfg_scale", str(args.cfg_scale)))
            if args.seed is not None:
                fields.append(("seed", str(args.seed)))
            if args.negative_prompt:
                fields.append(("negative_prompt", args.negative_prompt))

            files: list[tuple[str, Path]] = [("image[]", Path(p)) for p in args.image]
            if args.mask:
                files.append(("mask", Path(args.mask)))

            body_bytes, content_type = encode_multipart(fields, files)
            endpoint = f"{root_url}/v1/images/edits"
            raw = http_request(
                endpoint,
                method="POST",
                data=body_bytes,
                headers=build_headers(api_key, content_type),
                timeout=timeout,
            )
        else:
            payload: dict[str, Any] = {
                "model": model,
                "prompt": prompt,
                "n": args.n,
                "output_format": out_fmt,
                "response_format": "b64_json",
            }
            if size:
                payload["size"] = size
            if args.transparent:
                payload["background"] = "transparent"
            if args.steps is not None:
                payload["steps"] = args.steps
            if args.cfg_scale is not None:
                payload["cfg_scale"] = args.cfg_scale
            if args.seed is not None:
                payload["seed"] = args.seed
            if args.negative_prompt:
                payload["negative_prompt"] = args.negative_prompt

            endpoint = f"{root_url}/v1/images/generations"
            raw = http_request(
                endpoint,
                method="POST",
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=build_headers(api_key, "application/json"),
                timeout=timeout,
            )

        resp_json = json.loads(raw.decode("utf-8"))
        items = resp_json.get("data", [])
        if not items:
            raise RuntimeError(f"No image data returned from {endpoint}: {resp_json}")

        out_paths = output_paths_for(args.output, ext, len(items))
        saved_files: list[str] = []
        for item, out_path in zip(items, out_paths):
            b64 = item.get("b64_json")
            if b64:
                img_bytes = base64.b64decode(b64)
            elif item.get("url"):
                img_url = urllib.parse.urljoin(f"{root_url}/", item["url"])
                img_bytes = http_request(img_url, headers=build_headers(api_key), timeout=min(timeout, 120))
            else:
                raise RuntimeError(f"Item has neither b64_json nor url: {item}")
            out_path.write_bytes(img_bytes)
            saved_files.append(str(out_path.resolve()))
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    elapsed = round(time.monotonic() - t0, 2)
    if args.json:
        print(
            json.dumps(
                {
                    "mode": "edit" if is_edit else "generate",
                    "model": model,
                    "size": size or "auto",
                    "transparent": args.transparent,
                    "elapsed_sec": elapsed,
                    "files": saved_files,
                },
                ensure_ascii=False,
            )
        )
    else:
        for f in saved_files:
            print(f)
        print(f"Done ({'edit' if is_edit else 'generate'}, {elapsed}s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
