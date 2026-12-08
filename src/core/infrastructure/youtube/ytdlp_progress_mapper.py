# core/infrastructure/youtube/ytdlp_progress_mapper.py

def map_progress(progress_dict: dict) -> int | None:
    if progress_dict.get("status") != "downloading":
        return None

    total = progress_dict.get("total_bytes") or progress_dict.get("total_bytes_estimate")
    downloaded =  progress_dict.get("downloaded_bytes")

    if not total or not downloaded:
        return None

    return int((downloaded/total)*100)
