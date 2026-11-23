import React, { useState } from 'react';
import { Video, Clock, Crosshair, UserCheck, Play, Maximize2, X, RefreshCw, Eye } from 'lucide-react';
import { BACKEND_URL } from '../services/api';

export default function SearchResultCard({ result }) {
  const {
    rank,
    similarity_score,
    matched_timestamp,
    matched_frame,
    bbox_x1,
    bbox_y1,
    bbox_x2,
    bbox_y2,
    video,
    detected_person,
    crop_url,
    frame_url,
    video_url,
  } = result;

  const [activeModal, setActiveModal] = useState(null); // 'frame' | 'video' | null
  const [cropLoading, setCropLoading] = useState(true);
  const [cropError, setCropError] = useState(false);

  const scorePercentage = (similarity_score * 100).toFixed(1);
  const formattedTime = matched_timestamp != null ? `${matched_timestamp.toFixed(1)}s` : 'N/A';
  const trackId = detected_person?.track_id ?? '1';

  // Absolute URLs for media
  const resolvedCropUrl = crop_url ? `${BACKEND_URL}${crop_url}` : null;
  const resolvedFrameUrl = frame_url ? `${BACKEND_URL}${frame_url}` : null;
  const resolvedVideoUrl = video_url ? `${BACKEND_URL}${video_url}` : (video?.filename ? `${BACKEND_URL}/static/uploads/videos/${video.filename}` : null);

  // Playback start time (1 second buffer prior to match)
  const videoStartTime = Math.max(0, (matched_timestamp || 0) - 1.0);

  return (
    <>
      <div className="result-card">
        {/* Card Thumbnail / Person Crop */}
        <div className="card-thumbnail" style={{ position: 'relative', overflow: 'hidden' }}>
          <span className="card-badge-rank">Rank #{rank}</span>
          <span className="card-badge-score">{scorePercentage}% Match</span>

          {resolvedCropUrl && !cropError ? (
            <div
              style={{
                width: '100%',
                height: '100%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: 'pointer',
                position: 'relative',
              }}
              onClick={() => setActiveModal('frame')}
              title="Click to view full annotated frame"
            >
              {cropLoading && (
                <div style={{
                  position: 'absolute',
                  inset: 0,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  backgroundColor: '#0b0f19',
                }}>
                  <RefreshCw size={22} className="spinner" color="#38bdf8" />
                </div>
              )}
              <img
                src={resolvedCropUrl}
                alt={`Person Track #${trackId}`}
                style={{
                  maxHeight: '100%',
                  maxWidth: '100%',
                  objectFit: 'contain',
                  borderRadius: '4px',
                  boxShadow: '0 4px 12px rgba(0,0,0,0.5)',
                  transition: 'transform 0.2s',
                  display: cropLoading ? 'none' : 'block',
                }}
                onLoad={() => setCropLoading(false)}
                onError={() => {
                  setCropLoading(false);
                  setCropError(true);
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  bottom: 6,
                  right: 6,
                  backgroundColor: 'rgba(15, 23, 42, 0.8)',
                  padding: '2px 6px',
                  borderRadius: 4,
                  fontSize: 10,
                  color: '#94a3b8',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 3,
                }}
              >
                <Eye size={10} /> View Frame
              </div>
            </div>
          ) : (
            /* Fallback placeholder when crop image fails or is unavailable */
            <div
              style={{
                width: '75px',
                height: '110px',
                border: '2px solid #10b981',
                borderRadius: '4px',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                backgroundColor: 'rgba(16, 185, 129, 0.1)',
                position: 'relative',
              }}
            >
              <UserCheck size={28} color="#10b981" />
              <span style={{ fontSize: '10px', color: '#10b981', marginTop: '4px', fontWeight: 600 }}>
                Track ID #{trackId}
              </span>
            </div>
          )}
        </div>

        {/* Card Body */}
        <div className="card-body">
          <div className="card-title">
            <span style={{ fontWeight: 600, color: '#f8fafc', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={video?.original_filename || 'Video Feed'}>
              {video?.original_filename || 'Video Feed'}
            </span>
            <Video size={16} color="#38bdf8" style={{ flexShrink: 0 }} />
          </div>

          <div className="card-details">
            <div className="detail-row">
              <span>Timestamp:</span>
              <strong>{formattedTime} (Frame #{matched_frame ?? 'N/A'})</strong>
            </div>
            <div className="detail-row">
              <span>Track Duration:</span>
              <span>
                {detected_person?.first_timestamp?.toFixed(1) || 0}s – {detected_person?.last_timestamp?.toFixed(1) || 0}s
              </span>
            </div>
            <div className="detail-row">
              <span>Detection Confidence:</span>
              <span>{((detected_person?.avg_confidence || 0.9) * 100).toFixed(0)}%</span>
            </div>
            <div className="detail-row">
              <span>Bounding Box:</span>
              <span style={{ fontFamily: 'monospace', fontSize: '0.78rem' }}>
                [{Math.round(bbox_x1 || 0)}, {Math.round(bbox_y1 || 0)}, {Math.round(bbox_x2 || 0)}, {Math.round(bbox_y2 || 0)}]
              </span>
            </div>
          </div>
        </div>

        {/* Card Footer with Visual Media Actions */}
        <div className="card-footer" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            style={{
              color: '#94a3b8',
              display: 'flex',
              alignItems: 'center',
              gap: '0.35rem',
              fontSize: '0.825rem',
              padding: '0.3rem 0.6rem',
              borderRadius: '4px',
              backgroundColor: 'rgba(255,255,255,0.05)',
              border: '1px solid var(--border-color)',
            }}
            onClick={() => setActiveModal('frame')}
            title="View full annotated frame with bounding box"
          >
            <Eye size={13} color="#38bdf8" /> View Frame
          </button>

          {resolvedVideoUrl && (
            <button
              type="button"
              style={{
                color: '#34d399',
                fontWeight: 600,
                display: 'flex',
                alignItems: 'center',
                gap: '0.35rem',
                fontSize: '0.825rem',
                padding: '0.3rem 0.6rem',
                borderRadius: '4px',
                backgroundColor: 'rgba(16, 185, 129, 0.1)',
                border: '1px solid rgba(16, 185, 129, 0.3)',
              }}
              onClick={() => setActiveModal('video')}
              title={`Play video starting at ${formattedTime}`}
            >
              <Play size={13} fill="#34d399" color="#34d399" /> Play Video
            </button>
          )}
        </div>
      </div>

      {/* Frame Preview Modal */}
      {activeModal === 'frame' && resolvedFrameUrl && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 9999,
            backgroundColor: 'rgba(11, 15, 25, 0.85)',
            backdropFilter: 'blur(8px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '1.5rem',
          }}
          onClick={() => setActiveModal(null)}
        >
          <div
            style={{
              backgroundColor: 'var(--bg-card)',
              border: '1px solid var(--border-color)',
              borderRadius: 'var(--radius-lg)',
              maxWidth: '900px',
              width: '100%',
              overflow: 'hidden',
              boxShadow: 'var(--shadow-lg)',
              display: 'flex',
              flexDirection: 'column',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '1rem 1.25rem',
              borderBottom: '1px solid var(--border-color)',
            }}>
              <div>
                <h3 style={{ fontSize: '1.05rem', fontWeight: 600, margin: 0, color: '#f8fafc' }}>
                  Annotated Frame — Track #{trackId}
                </h3>
                <span style={{ fontSize: '0.825rem', color: '#94a3b8' }}>
                  {video?.original_filename || 'Video Feed'} • Frame #{matched_frame} • Timestamp {formattedTime}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setActiveModal(null)}
                style={{
                  color: '#94a3b8',
                  padding: '0.35rem',
                  borderRadius: '4px',
                  backgroundColor: 'rgba(255,255,255,0.06)',
                }}
              >
                <X size={18} />
              </button>
            </div>

            {/* Modal Image Body */}
            <div style={{
              padding: '1rem',
              backgroundColor: '#090d16',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              maxHeight: '65vh',
              overflow: 'hidden',
            }}>
              <img
                src={resolvedFrameUrl}
                alt={`Annotated Frame at ${formattedTime}`}
                style={{
                  maxWidth: '100%',
                  maxHeight: '60vh',
                  objectFit: 'contain',
                  borderRadius: '4px',
                }}
              />
            </div>

            {/* Modal Footer */}
            <div style={{
              padding: '0.85rem 1.25rem',
              borderTop: '1px solid var(--border-color)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              backgroundColor: 'rgba(15, 23, 42, 0.4)',
            }}>
              <div style={{ fontSize: '0.85rem', color: '#94a3b8' }}>
                Match Confidence: <strong style={{ color: '#34d399' }}>{scorePercentage}%</strong>
              </div>
              {resolvedVideoUrl && (
                <button
                  type="button"
                  onClick={() => setActiveModal('video')}
                  style={{
                    backgroundColor: '#2563eb',
                    color: 'white',
                    padding: '0.45rem 1rem',
                    borderRadius: 'var(--radius-sm)',
                    fontSize: '0.85rem',
                    fontWeight: 600,
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.4rem',
                  }}
                >
                  <Play size={14} fill="white" /> Switch to Video Playback
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Video Playback Modal */}
      {activeModal === 'video' && resolvedVideoUrl && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 9999,
            backgroundColor: 'rgba(11, 15, 25, 0.9)',
            backdropFilter: 'blur(8px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '1.5rem',
          }}
          onClick={() => setActiveModal(null)}
        >
          <div
            style={{
              backgroundColor: 'var(--bg-card)',
              border: '1px solid var(--border-color)',
              borderRadius: 'var(--radius-lg)',
              maxWidth: '920px',
              width: '100%',
              overflow: 'hidden',
              boxShadow: 'var(--shadow-lg)',
              display: 'flex',
              flexDirection: 'column',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '1rem 1.25rem',
              borderBottom: '1px solid var(--border-color)',
            }}>
              <div>
                <h3 style={{ fontSize: '1.05rem', fontWeight: 600, margin: 0, color: '#f8fafc' }}>
                  Video Playback — {video?.original_filename || 'Video Feed'}
                </h3>
                <span style={{ fontSize: '0.825rem', color: '#94a3b8' }}>
                  Target Match at <strong>{formattedTime}</strong> • Playing with ±1s context window
                </span>
              </div>
              <button
                type="button"
                onClick={() => setActiveModal(null)}
                style={{
                  color: '#94a3b8',
                  padding: '0.35rem',
                  borderRadius: '4px',
                  backgroundColor: 'rgba(255,255,255,0.06)',
                }}
              >
                <X size={18} />
              </button>
            </div>

            {/* Video Player */}
            <div style={{
              backgroundColor: '#000',
              position: 'relative',
              maxHeight: '65vh',
              display: 'flex',
              justifyContent: 'center',
            }}>
              <video
                src={`${resolvedVideoUrl}#t=${videoStartTime}`}
                controls
                autoPlay
                playsInline
                style={{
                  width: '100%',
                  maxHeight: '60vh',
                  outline: 'none',
                }}
              >
                Your browser does not support HTML5 video playback.
              </video>
            </div>

            {/* Modal Footer */}
            <div style={{
              padding: '0.85rem 1.25rem',
              borderTop: '1px solid var(--border-color)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              backgroundColor: 'rgba(15, 23, 42, 0.4)',
            }}>
              <span style={{ fontSize: '0.825rem', color: '#64748b' }}>
                Use video seek controls to inspect surrounding frames.
              </span>
              <button
                type="button"
                onClick={() => setActiveModal('frame')}
                style={{
                  backgroundColor: 'transparent',
                  border: '1px solid var(--border-color)',
                  color: '#38bdf8',
                  padding: '0.45rem 0.85rem',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '0.825rem',
                  fontWeight: 500,
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                }}
              >
                <Eye size={13} /> View Static Annotated Frame
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
