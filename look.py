# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Lets the model look at a drawing the way an engineer does: whole sheet, then zoom.

The task container often has no PDF renderer, and a drawing's text layer loses
which note belongs to which detail. So the page is fetched from the container
and rendered here, in the harness's own container.
"""

from __future__ import annotations

import base64
import io
import shlex

import taskbridge

LONG_SIDE = 1568  # pixels on the longer side; larger pictures are scaled down by most models anyway
PART = 9_000_000  # bytes one read returns (the protocol's limit is 10 MB)
MAX_BYTES = 200_000_000


class LookError(ValueError):
  """The file cannot be shown; the message tells the model why."""


async def fetch(session: taskbridge.Session, path: str) -> bytes:
  """Reads a file of any size from the task container."""
  result = await session.read_result(path)
  if not result.get("ok"):
    raise LookError(str(result.get("error")))
  if not result.get("truncated"):
    return base64.b64decode(result["content_b64"])
  size = int(result.get("size") or 0)
  if size > MAX_BYTES:
    raise LookError(f"{path} is {size / 1e6:.0f} MB, too large to show")
  stem = "/tmp/.redline/part-"
  made = await session.exec(
      f"mkdir -p /tmp/.redline && rm -f {stem}* && split -b {PART} -a 3 -d"
      f" {shlex.quote(path)} {stem} && ls {stem}*",
      120,
  )
  if made.get("exit_code") != 0:
    raise LookError(f"could not read {path}: {made.get('output')}")
  data = b"".join([await session.read_file(p) for p in made["output"].split()])
  await session.exec(f"rm -f {stem}*")
  return data


def box_of(box) -> tuple[float, float, float, float]:
  """Checks a [left, top, right, bottom] box given as fractions of the page."""
  if not box:
    return 0.0, 0.0, 1.0, 1.0
  try:
    left, top, right, bottom = (min(1.0, max(0.0, float(v))) for v in box)
  except (TypeError, ValueError) as exc:
    raise LookError("box is four numbers from 0 to 1: left, top, right, bottom") from exc
  if right - left < 0.01 or bottom - top < 0.01:
    raise LookError("the box is empty: right must be larger than left, and bottom larger than top")
  return left, top, right, bottom


def render(data: bytes, name: str, page: int = 1, box=None) -> tuple[bytes, str]:
  """Renders one page or picture, cropped to `box`.

  Args:
    data: The file's bytes.
    name: The file's name, for messages.
    page: Page of a PDF or frame of a TIFF, from 1.
    box: Part to show, as fractions of the page.

  Returns:
    A JPEG and a line of text about it (page size and, for a PDF, the text in
    the box).
  """
  from PIL import Image  # pylint: disable=g-import-not-at-top

  Image.MAX_IMAGE_PIXELS = 400_000_000
  left, top, right, bottom = box_of(box)
  if data[:5] == b"%PDF-" or b"%PDF-" in data[:1024]:
    import pypdfium2  # pylint: disable=g-import-not-at-top

    pdf = pypdfium2.PdfDocument(data)
    try:
      if not 1 <= page <= len(pdf):
        raise LookError(f"{name} has {len(pdf)} pages")
      sheet = pdf[page - 1]
      width, height = sheet.get_size()
      scale = LONG_SIDE / max((right - left) * width, (bottom - top) * height)
      picture = sheet.render(
          scale=min(scale, 12),
          crop=(left * width, (1 - bottom) * height, (1 - right) * width, top * height),
          may_draw_forms=False,
      ).to_pil()
      text = sheet.get_textpage().get_text_bounded(
          left=left * width, right=right * width, top=(1 - top) * height, bottom=(1 - bottom) * height
      )
      about = f"{name}, page {page} of {len(pdf)}, {width / 72:.1f} x {height / 72:.1f} in"
      text = "\n".join(line.rstrip() for line in text.splitlines() if line.strip())
      about += f"\nText in view:\n{text}" if text else "\nNo text layer here: read the picture."
    finally:
      pdf.close()
  else:
    try:
      picture = Image.open(io.BytesIO(data))
      picture.seek(max(0, page - 1))
    except EOFError as exc:
      raise LookError(f"{name} has no page {page}") from exc
    except Exception as exc:
      raise LookError(f"{name} is not a PDF or a picture ({type(exc).__name__})") from exc
    width, height = picture.size
    about = f"{name}, {width} x {height} px"
    picture = picture.crop((int(left * width), int(top * height), int(right * width), int(bottom * height)))
  picture = picture.convert("RGB")
  if max(picture.size) > LONG_SIDE:
    picture.thumbnail((LONG_SIDE, LONG_SIDE), Image.LANCZOS)
  out = io.BytesIO()
  picture.save(out, "JPEG", quality=82)
  return out.getvalue(), about


def message(jpeg: bytes, about: str) -> dict:
  """Wraps a picture as a chat message."""
  return {
      "role": "user",
      "content": [
          {"type": "text", "text": f"[picture] {about}"},
          {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(jpeg).decode()}"}},
      ],
  }
