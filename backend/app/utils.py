from pathlib import Path
def safe_image_url(path:str)->str:return "/uploads/"+Path(path).name
