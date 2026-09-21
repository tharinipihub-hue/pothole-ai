import { useEffect, useRef, useState } from 'react';
import LocationMap from './components/LocationMap.jsx';

const API = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

async function api(path, options = {}) {
  const r = await fetch(API + path, options);
  const raw = await r.text();

  let body;

  try {
    body = JSON.parse(raw);
  } catch {
    body = {
      detail: r.ok
        ? 'Server returned an invalid response.'
        : `Server returned HTTP ${r.status}.`,
    };
  }

  if (!r.ok) {
    throw new Error(body.detail || `Request failed (HTTP ${r.status}).`);
  }

  return body;
}

export default function App() {
  const video = useRef(null);
  const canvas = useRef(null);
  const stream = useRef(null);
  const fileInput = useRef(null);

  const [status, setStatus] = useState('Camera inactive');
  const [error, setError] = useState('');
  const [image, setImage] = useState(null);
  const [result, setResult] = useState(null);
  const [location, setLocation] = useState(null);
  const [complaint, setComplaint] = useState(null);
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState(false);

  const [locationChoice, setLocationChoice] = useState(null);

  const [searchText, setSearchText] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [selectedLocation, setSelectedLocation] = useState(null);

  useEffect(() => {
    api('/api/health')
      .then((x) => setDemo(x.demo_mode))
      .catch(() =>
        setError(
          'Backend unavailable. Start the FastAPI server and check VITE_API_BASE_URL.'
        )
      );

    loadHistory();

    return () => {
      stream.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  const loadHistory = () =>
    api('/api/complaints')
      .then(setHistory)
      .catch(() => {});

  function resetWorkflow() {
    setResult(null);
    setLocation(null);
    setComplaint(null);
    setLocationChoice(null);
    setSearchText('');
    setSearchResults([]);
    setSelectedLocation(null);
    setError('');
    setImage(null);
    setStatus('Ready for next image');
  }

  async function startCamera() {
    setError('');

    if (!navigator.mediaDevices?.getUserMedia) {
      setError('This browser does not support camera access.');
      return;
    }

    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: 'environment' },
        },
        audio: false,
      });

      video.current.srcObject = stream.current;
      setStatus('Camera active');
    } catch (e) {
      setError(`Camera unavailable: ${e.message}`);
      setStatus('Camera inactive');
    }
  }

  async function analyzeBlob(blob, filename = 'evidence.jpg') {
    setError('');
    setBusy(true);

    setResult(null);
    setLocation(null);
    setComplaint(null);
    setLocationChoice(null);
    setSearchResults([]);
    setSelectedLocation(null);

    const objectUrl = URL.createObjectURL(blob);
    setImage(objectUrl);

    try {
      setStatus('Analyzing image with AI…');

      const formData = new FormData();
      formData.append('image', blob, filename);

      const analysis = await api('/api/analyze', {
        method: 'POST',
        body: formData,
      });

      setResult(analysis);

      if (!analysis.pothole_detected) {
        setStatus('No pothole detected');

        setError(
          'This image does not appear to contain a pothole. Please try again with a clear pothole image.'
        );

        return;
      }

      if (!analysis.can_create_complaint) {
        setStatus('Pothole confidence too low');

        setError(
          'A pothole was detected, but the confidence is not high enough to create a complaint.'
        );

        return;
      }

      setStatus('Pothole confirmed — choose the pothole location.');
    } catch (e) {
      setError(e.message);
      setStatus('Analysis failed');
    } finally {
      setBusy(false);
    }
  }

  async function capture() {
    if (!video.current?.videoWidth) {
      setError('Start the camera and wait for its preview first.');
      return;
    }

    const c = canvas.current;

    c.width = video.current.videoWidth;
    c.height = video.current.videoHeight;

    const ctx = c.getContext('2d');

    ctx.drawImage(
      video.current,
      0,
      0,
      video.current.videoWidth,
      video.current.videoHeight
    );

    const blob = await new Promise((resolve) =>
      c.toBlob(resolve, 'image/jpeg', 0.9)
    );

    if (!blob) {
      setError('Could not capture the camera image.');
      return;
    }

    await analyzeBlob(blob, 'camera-evidence.jpg');
  }

  async function handleImageUpload(event) {
    const file = event.target.files?.[0];

    if (!file) return;

    if (!file.type.startsWith('image/')) {
      setError('Please select an image file.');
      return;
    }

    await analyzeBlob(file, file.name);

    event.target.value = '';
  }

  function chooseLiveLocation() {
    setLocationChoice('live');
    setError('');

    if (!navigator.geolocation) {
      setError('Geolocation is not supported by this browser.');
      return;
    }

    setStatus('Requesting live GPS location…');

    navigator.geolocation.getCurrentPosition(
      async (position) => {
        const loc = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          captured_at: new Date(position.timestamp).toISOString(),
        };

        await finishLocation(loc);
      },
      (e) => {
        setError(
          `Live location unavailable: ${e.message}. You can choose Set Location instead.`
        );

        setStatus('Live location unavailable');
        setLocationChoice(null);
      },
      {
        enableHighAccuracy: true,
        timeout: 15000,
        maximumAge: 0,
      }
    );
  }

  function chooseManualLocation() {
    setLocationChoice('manual');
    setError('');
    setSearchResults([]);
    setSelectedLocation(null);
    setSearchText('');
    setStatus('Search for the location where the pothole occurred.');
  }

  async function searchLocation() {
    const query = searchText.trim();

    if (!query) {
      setError('Enter an address or place to search.');
      return;
    }

    setError('');
    setSearchResults([]);
    setSelectedLocation(null);
    setBusy(true);
    setStatus('Searching location…');

    try {
      /*
       * Nominatim / OpenStreetMap geocoding.
       * The user's address is converted automatically
       * into latitude and longitude.
       */
      const url =
        'https://nominatim.openstreetmap.org/search' +
        `?format=jsonv2&limit=5&addressdetails=1&q=${encodeURIComponent(query)}`;

      const response = await fetch(url);

      if (!response.ok) {
        throw new Error('Location search failed.');
      }

      const results = await response.json();

      if (!results.length) {
        setStatus('No matching locations found.');
        setError(
          'No location was found. Try a more specific address or landmark.'
        );
        return;
      }

      setSearchResults(results);
      setStatus('Select the pothole location.');
    } catch (e) {
      setError(`Location search failed: ${e.message}`);
      setStatus('Location search failed');
    } finally {
      setBusy(false);
    }
  }

  function selectSearchResult(item) {
    const loc = {
      latitude: Number(item.lat),
      longitude: Number(item.lon),
      address: item.display_name,
      captured_at: new Date().toISOString(),
    };

    setSelectedLocation(loc);
    setSearchResults([]);
    setStatus('Location selected. Confirm it to continue.');
  }

  async function confirmManualLocation() {
    if (!selectedLocation) {
      setError('Please search and select a location first.');
      return;
    }

    await finishLocation(selectedLocation);
  }

  async function finishLocation(loc) {
    if (!result?.id) {
      setError('No valid pothole detection is available.');
      return;
    }

    setError('');
    setBusy(true);

    try {
      setStatus('Location selected — finding address…');

      /*
       * If the location came from search, it already has
       * an address. For live GPS, get the address from
       * the existing backend reverse-geocoding endpoint.
       */
      if (!loc.address) {
        try {
          const data = await api(
            `/api/reverse-geocode?latitude=${loc.latitude}&longitude=${loc.longitude}`
          );

          loc.address = data.address;
        } catch {
          loc.address = '';
        }
      }

      setLocation(loc);

      setStatus('Address ready — creating complaint automatically…');

      const generatedComplaint = await api('/api/complaints/generate', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          detection_id: result.id,
          latitude: loc.latitude,
          longitude: loc.longitude,
          address: loc.address || '',
          captured_at: loc.captured_at,
        }),
      });

      setComplaint(generatedComplaint);

      setStatus('Complaint generated — submitting automatically…');

      const submittedComplaint = await api(
        `/api/complaints/${generatedComplaint.id}/submit`,
        {
          method: 'POST',
        }
      );

      setComplaint(submittedComplaint);

      await loadHistory();

      setStatus('✓ Complaint raised successfully');
    } catch (e) {
      setError(`Complaint processing failed: ${e.message}`);
      setStatus('Complaint processing failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <header>
        <div>
          <h1>Pothole AI</h1>

          <p>
            AI-powered pothole detection, location selection,
            automatic complaint generation, and mock civic reporting.
          </p>
        </div>

        {demo && <span className="badge">DEMO AI MODE</span>}
      </header>

      {error && <div className="error">{error}</div>}

      <section className="grid">
        <article className="card camera">
          <h2>Camera / Image Evidence</h2>

          <video
            ref={video}
            autoPlay
            playsInline
            muted
          />

          <canvas ref={canvas} hidden />

          {image && (
            <img
              src={image}
              alt="Captured road evidence"
            />
          )}

          <p className="status">{status}</p>

          <div className="actions">
            <button
              onClick={startCamera}
              disabled={busy}
            >
              Start Camera
            </button>

            <button
              className="primary"
              disabled={busy}
              onClick={capture}
            >
              Capture & Detect
            </button>

            <button
              disabled={busy}
              onClick={() => fileInput.current?.click()}
            >
              Upload Image
            </button>

            <input
              ref={fileInput}
              type="file"
              accept="image/*"
              capture="environment"
              hidden
              onChange={handleImageUpload}
            />
          </div>

          <small>
            Capture a new pothole or upload an older pothole image.
          </small>
        </article>

        <article className="card">
          <h2>AI Assessment</h2>

          {!result ? (
            <p>Capture or upload an image to begin.</p>
          ) : (
            <>
              <strong
                className={
                  result.pothole_detected ? 'yes' : 'no'
                }
              >
                {result.pothole_detected
                  ? 'POTHOLE DETECTED'
                  : 'NO POTHOLE DETECTED'}
              </strong>

              <dl>
                <dt>Confidence</dt>
                <dd>{result.confidence}%</dd>

                <dt>Severity</dt>
                <dd>{result.severity || '—'}</dd>
              </dl>

              <p>
                {result.reason || result.description}
              </p>

              {result.evidence && (
                <p className="muted">
                  Evidence: {result.evidence}
                </p>
              )}

              {!result.pothole_detected && (
                <p className="notice">
                  This image does not appear to contain a pothole.
                  No location or complaint will be created.
                </p>
              )}

              {result.pothole_detected &&
                !result.can_create_complaint && (
                  <p className="notice">
                    A pothole was detected, but the confidence
                    is not sufficient for automatic reporting.
                  </p>
                )}

              {result.pothole_detected &&
                result.can_create_complaint &&
                !locationChoice && (
                  <p className="notice">
                    Pothole confirmed. Choose where the pothole
                    actually occurred.
                  </p>
                )}
            </>
          )}
        </article>
      </section>

      {result?.pothole_detected &&
        result?.can_create_complaint && (
          <section className="card">
            <h2>Where did this pothole occur?</h2>

            {!locationChoice && (
              <>
                <p>
                  If you are currently at the pothole, use live GPS.
                  If this is an older uploaded image, search for
                  the location where the pothole actually occurred.
                </p>

                <div className="actions">
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={chooseLiveLocation}
                  >
                    📍 Use Live Location
                  </button>

                  <button
                    disabled={busy}
                    onClick={chooseManualLocation}
                  >
                    🗺️ Set Location
                  </button>
                </div>
              </>
            )}

            {locationChoice === 'live' && !location && (
              <p className="status">
                Requesting your current GPS location…
              </p>
            )}

            {locationChoice === 'manual' && !location && (
              <>
                <p>
                  Search for the address, road, landmark, or place
                  where the pothole occurred.
                </p>

                <div className="manual-location">
                  <input
                    type="text"
                    placeholder="Search address or place..."
                    value={searchText}
                    onChange={(e) =>
                      setSearchText(e.target.value)
                    }
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        searchLocation();
                      }
                    }}
                  />

                  <button
                    className="primary"
                    disabled={busy}
                    onClick={searchLocation}
                  >
                    Search Location
                  </button>
                </div>

                {searchResults.length > 0 && (
                  <div className="location-results">
                    <h3>Select the pothole location</h3>

                    {searchResults.map((item) => (
                      <button
                        key={item.place_id}
                        className="location-result"
                        onClick={() =>
                          selectSearchResult(item)
                        }
                      >
                        <strong>
                          {item.name || item.display_name}
                        </strong>

                        <span>
                          {item.display_name}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {selectedLocation && (
                  <>
                    <div className="notice">
                      <strong>
                        Selected Location
                      </strong>

                      <p>
                        {selectedLocation.address}
                      </p>
                    </div>

                    <LocationMap
                      location={selectedLocation}
                    />

                    <button
                      className="primary"
                      disabled={busy}
                      onClick={confirmManualLocation}
                    >
                      Confirm Location & Continue
                    </button>
                  </>
                )}
              </>
            )}
          </section>
        )}

      <section className="grid">
        <article className="card">
          <h2>Location</h2>

          {location ? (
            <>
              <dl>
                <dt>Latitude</dt>
                <dd>
                  {location.latitude.toFixed(6)}
                </dd>

                <dt>Longitude</dt>
                <dd>
                  {location.longitude.toFixed(6)}
                </dd>
              </dl>

              <p>
                {location.address ||
                  'Address lookup unavailable; coordinates will be used.'}
              </p>

              <LocationMap location={location} />
            </>
          ) : (
            <p className="muted">
              Location will be selected after a confirmed pothole.
            </p>
          )}
        </article>

        <article className="card">
          <h2>Complaint — Automatic Mock Submission</h2>

          {!complaint ? (
            <p className="muted">
              Complaint will be generated and submitted
              automatically after the location is confirmed.
            </p>
          ) : (
            <>
              <h3>{complaint.title}</h3>

              <p>{complaint.description}</p>

              <p className="status">
                {complaint.status}

                {complaint.complaint_number &&
                  ` · ${complaint.complaint_number}`}
              </p>

              {complaint.complaint_number && (
                <div className="notice">
                  <strong>✓ Complaint Raised</strong>

                  <p>
                    Complaint Number:{' '}
                    {complaint.complaint_number}
                  </p>

                  <p>
                    The complaint was automatically generated
                    and submitted in the demo system.
                  </p>
                </div>
              )}
            </>
          )}

          <p className="muted">
            No government system is contacted. Submission is
            simulated for the POC.
          </p>
        </article>
      </section>

      <section className="card">
        <h2>Complaint History</h2>

        {history.length ? (
          <ul className="history">
            {history.map((c) => (
              <li key={c.id}>
                <b>
                  {c.complaint_number ||
                    'Draft complaint'}
                </b>

                <span>
                  {c.status} ·{' '}
                  {Number(c.latitude).toFixed(5)},{' '}
                  {Number(c.longitude).toFixed(5)} ·{' '}
                  {new Date(
                    c.created_at
                  ).toLocaleDateString()}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p>No complaints have been generated yet.</p>
        )}

        {(complaint?.complaint_number ||
          result?.pothole_detected === false) && (
          <button
            className="primary"
            onClick={resetWorkflow}
            disabled={busy}
          >
            Detect Another Pothole
          </button>
        )}
      </section>
    </main>
  );
}
