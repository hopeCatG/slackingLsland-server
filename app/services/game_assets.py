"""小游戏的图片校验、COS 存储和访问地址。"""

from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.models.games import GameAsset
from app.services.tencent_cos import get_cos_client

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_IMAGE_EDGE = 4096
TILE_IMAGE_EDGE = 512
_IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")


def normalize_tile_image(content: bytes) -> tuple[bytes, int, int, str, str]:
    """按实际内容解码，校正相机方向并转为静态 JPEG 或 PNG。

    先检查尺寸再解码像素，避免小文件解压成超大图片。重新编码会移除
    原文件里的 EXIF 等元数据，主题图片的显示尺寸也由这里统一控制。
    """
    try:
        with Image.open(BytesIO(content), formats=_IMAGE_FORMATS) as original:
            if max(original.size) > MAX_IMAGE_EDGE:
                raise HTTPException(422, "图片宽高均需在 4096 像素以内")
            if getattr(original, "is_animated", False):
                raise HTTPException(422, "请选择静态图片")

            image = ImageOps.exif_transpose(original)
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            image.info.clear()
            image.thumbnail((TILE_IMAGE_EDGE, TILE_IMAGE_EDGE))
            output = BytesIO()
            if has_alpha:
                image.save(output, "PNG")
                return output.getvalue(), image.width, image.height, "image/png", "png"
            image.save(output, "JPEG", quality=88, optimize=True)
            return output.getvalue(), image.width, image.height, "image/jpeg", "jpg"
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "图片无法读取，请选择 JPG、PNG 或 WEBP 图片") from exc


def upload_game_asset(db: Session, user_id: int, file: UploadFile) -> dict:
    """在 FastAPI 的同步工作线程中处理图片与 COS I/O。"""
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not content or len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(422, "请选择一张不超过 5 MB 的图片")

    image, width, height, mime_type, suffix = normalize_tile_image(content)
    client, bucket, _ = get_cos_client(db)
    object_key = f"game-tiles/{user_id}/{uuid4().hex}.{suffix}"
    asset = GameAsset(
        owner_user_id=user_id,
        object_key=object_key,
        mime_type=mime_type,
        byte_size=len(image),
        width=width,
        height=height,
    )
    db.add(asset)
    db.flush()

    try:
        client.put_object(Bucket=bucket, Key=object_key, Body=image, ContentType=mime_type, ACL="private")
        url = client.get_presigned_url(Bucket=bucket, Key=object_key, Method="GET", Expired=3600)
    except Exception as exc:
        # COS 调用失败时回滚素材记录。孤立对象可按 game-tiles 前缀定期核对。
        db.rollback()
        raise HTTPException(502, "方块图片上传失败，请稍后重试") from exc

    db.commit()
    return {"id": str(asset.id), "url": url, "width": width, "height": height}


def get_game_asset_urls(db: Session, assets: list[GameAsset]) -> dict[int, str]:
    """调用方先按主题归属筛素材。此处仅为已授权的对象生成限时链接。"""
    urls: dict[int, str] = {}
    cos_assets = []
    for asset in assets:
        # 官方首发素材随 H5 构建发布，不需要在任何 COS 环境重复上传。
        if asset.owner_user_id is None and asset.object_key.startswith("builtin/"):
            urls[asset.id] = f"./game-assets/{asset.object_key.removeprefix('builtin/')}"
        else:
            cos_assets.append(asset)

    if cos_assets:
        client, bucket, _ = get_cos_client(db)
        for asset in cos_assets:
            urls[asset.id] = client.get_presigned_url(Bucket=bucket, Key=asset.object_key, Method="GET", Expired=3600)
    return urls
