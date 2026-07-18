"""
NCM 文件解密核心模块
===================
实现 .ncm 文件到 .flac/.mp3 的解密转换，保留元数据和封面。
"""

import os
import struct
import base64
import json
from Crypto.Cipher import AES
from mutagen.flac import FLAC, Picture
from mutagen.mp3 import MP3
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TALB, TRCK, TDRC

# 网易云音乐 NCM 解密使用的固定密钥
CORE_KEY = bytes.fromhex("687A4852416D736F356B496E62617857")  # 用于解密核心密钥
META_KEY = bytes.fromhex("2331346C6A6B5F215C5D2630553C2728")  # 用于解密元数据


def _unpad(data):
    """去除 PKCS7 填充"""
    return data[: -data[-1]]


def _build_key_box(key_data):
    """根据解密后的密钥数据生成 256 字节密钥盒"""
    key_box = bytearray(range(256))
    c = 0
    last_byte = 0
    key_offset = 0
    key_length = len(key_data)

    for i in range(256):
        swap = key_box[i]
        c = (swap + last_byte + key_data[key_offset]) & 0xFF
        key_offset += 1
        if key_offset >= key_length:
            key_offset = 0
        key_box[i] = key_box[c]
        key_box[c] = swap
        last_byte = c

    return key_box


def _xor_audio(data, key_box):
    """使用密钥盒对音频数据进行逐字节异或解密"""
    result = bytearray(data)
    length = len(data)
    for i in range(1, length + 1):
        j = i & 0xFF
        result[i - 1] ^= key_box[(key_box[j] + key_box[(key_box[j] + j) & 0xFF]) & 0xFF]
    return bytes(result)


def _write_tags_flac(file_path, meta_info, image_data):
    """为 FLAC 文件写入元数据标签和封面"""
    audio = FLAC(file_path)
    audio["title"] = meta_info.get("musicName", "")
    audio["artist"] = meta_info.get("artist", [[""]])[0][0]
    audio["album"] = meta_info.get("album", "")
    audio["albumartist"] = meta_info.get("artist", [[""]])[0][0]

    if image_data:
        pic = Picture()
        pic.data = image_data
        pic.type = 3  # Front cover
        pic.mime = "image/jpeg" if image_data[:3] == b"\xff\xd8\xff" else "image/png"
        pic.desc = "Cover"
        pic.width = 0
        pic.height = 0
        pic.depth = 0
        audio.add_picture(pic)

    audio.save()


def _write_tags_mp3(file_path, meta_info, image_data):
    """为 MP3 文件写入 ID3 标签和封面"""
    audio = MP3(file_path, ID3=ID3)
    audio.add_tags()

    audio["TIT2"] = TIT2(encoding=3, text=meta_info.get("musicName", ""))
    audio["TPE1"] = TPE1(encoding=3, text=meta_info.get("artist", [[""]])[0][0])
    audio["TALB"] = TALB(encoding=3, text=meta_info.get("album", ""))

    if image_data:
        mime = "image/jpeg" if image_data[:3] == b"\xff\xd8\xff" else "image/png"
        audio["APIC"] = APIC(
            encoding=3, mime=mime, type=3, desc="Cover", data=image_data
        )

    audio.save()


def decrypt_ncm(ncm_path, output_dir=None, output_format="flac"):
    """
    解密单个 .ncm 文件并保存为通用音频格式。

    Parameters
    ----------
    ncm_path : str
        .ncm 文件路径。
    output_dir : str, optional
        输出目录，默认与输入文件同目录。
    output_format : str
        输出格式，"flac" 或 "mp3"。

    Returns
    -------
    tuple or None
        (output_path, song_name)，解密失败时抛出异常。
    """
    with open(ncm_path, "rb") as f:
        # 1. 验证文件头魔数 "CTENFDAM"
        header = f.read(8)
        if header != b"CTENFDAM":
            raise ValueError("无效的 NCM 文件：文件头不匹配")

        # 2. 跳过 2 字节 gap
        f.seek(2, 1)

        # 3. 读取加密密钥数据
        key_length = struct.unpack("<I", f.read(4))[0]
        key_data = f.read(key_length)

        # 与 0x64 异或得到真正的 AES 密文
        key_data = bytearray(key_data)
        for i in range(len(key_data)):
            key_data[i] ^= 0x64

        # AES-ECB 解密核心密钥
        cipher = AES.new(CORE_KEY, AES.MODE_ECB)
        key_data = _unpad(cipher.decrypt(bytes(key_data)))

        # 跳过前 17 字节（固定盐值）
        key_data = key_data[17:]

        # 4. 生成密钥盒（用于后续音频数据解密）
        key_box = _build_key_box(key_data)

        # 5. 读取元数据块
        meta_length = struct.unpack("<I", f.read(4))[0]
        meta_data = f.read(meta_length)

        # 与 0x63 异或
        meta_data = bytearray(meta_data)
        for i in range(len(meta_data)):
            meta_data[i] ^= 0x63

        # 去掉 "163key(Don't modify):" 前缀，Base64 解码
        meta_data = base64.b64decode(bytes(meta_data[22:]))

        # AES-ECB 解密元数据
        cipher = AES.new(META_KEY, AES.MODE_ECB)
        meta_data = _unpad(cipher.decrypt(meta_data))

        # 去掉 "music:" 前缀，解析 JSON
        meta_str = meta_data[6:].decode("utf-8")
        meta_info = json.loads(meta_str)

        # 6. 跳过 CRC32 校验值（4 字节）和 5 字节 gap
        f.read(4)  # CRC32
        f.seek(5, 1)

        # 7. 读取封面图片
        image_size = struct.unpack("<I", f.read(4))[0]
        image_data = f.read(image_size) if image_size > 0 else None

        # 8. 读取并解密音频数据
        chunks = []
        while True:
            chunk = f.read(0x8000)
            if not chunk:
                break
            chunks.append(chunk)
        audio_data = bytearray().join(chunks)
        audio_data = _xor_audio(audio_data, key_box)

    # 9. 确定输出路径
    if output_dir is None:
        output_dir = os.path.dirname(ncm_path)
    os.makedirs(output_dir, exist_ok=True)

    song_name = meta_info.get("musicName", "未知歌曲")
    artist = meta_info.get("artist", [["未知艺术家"]])[0][0]

    output_name = f"{song_name} - {artist}.{output_format}"
    output_path = os.path.join(output_dir, output_name)

    # 处理文件名冲突
    counter = 1
    while os.path.exists(output_path):
        name_base = f"{song_name} - {artist} ({counter})"
        output_path = os.path.join(output_dir, f"{name_base}.{output_format}")
        counter += 1

    # 10. 写入音频文件
    with open(output_path, "wb") as f:
        f.write(audio_data)

    # 11. 写入元数据和封面
    if output_format == "flac":
        _write_tags_flac(output_path, meta_info, image_data)
    else:
        _write_tags_mp3(output_path, meta_info, image_data)

    return output_path, song_name