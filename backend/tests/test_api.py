import io
from fastapi.testclient import TestClient
from PIL import Image
from app import main
from app.config import settings
from app.schemas import VisionAnalysis

def image_bytes():
    image=Image.new("RGB",(32,32),(100,100,100));out=io.BytesIO();image.save(out,"JPEG");return out.getvalue()
def test_flow(tmp_path,monkeypatch):
    settings.database_url=f"sqlite:///{tmp_path / 'test.sqlite3'}"
    main.initialize()
    monkeypatch.setattr(main,"analyze_image",lambda *_:VisionAnalysis(pothole_detected=True,confidence=88,severity="medium",description="Visible depressed pavement.",evidence="Localized road damage."))
    with TestClient(main.app) as client:
        assert client.get('/api/health').status_code==200
        bad=client.post('/api/analyze',files={'image':('x.txt',b'bad','text/plain')});assert bad.status_code==415
        result=client.post('/api/analyze',files={'image':('road.jpg',image_bytes(),'image/jpeg')});assert result.status_code==200
        detection=result.json();assert detection['can_create_complaint'] is True;assert 'reason' in detection
        created=client.post('/api/complaints/generate',json={'detection_id':detection['id'],'latitude':12.1,'longitude':77.2});assert created.status_code==200
        complaint=client.post(f"/api/complaints/{created.json()['id']}/submit");assert complaint.json()['status']=='SUBMITTED — DEMO'
        assert len(client.get('/api/complaints').json())==1
def test_low_confidence_blocks_complaint(tmp_path,monkeypatch):
    settings.database_url=f"sqlite:///{tmp_path / 'low.sqlite3'}";main.initialize()
    monkeypatch.setattr(main,"analyze_image",lambda *_:VisionAnalysis(pothole_detected=True,confidence=20,severity="small",description="Uncertain.",evidence=""))
    with TestClient(main.app) as client:
        d=client.post('/api/analyze',files={'image':('road.jpg',image_bytes(),'image/jpeg')}).json();assert not d['can_create_complaint']
        assert client.post('/api/complaints/generate',json={'detection_id':d['id'],'latitude':12.1,'longitude':77.2}).status_code==409
