import { useState, useEffect, useRef } from 'react';
import { checkForUpdate, subscribeUpdate } from '../utils/updateService';

export default function UpdateBanner({ onOpenModal, onAutoOpen }) {
  const [updateInfo, setUpdateInfo] = useState(null);
  const onAutoOpenRef = useRef(onAutoOpen);
  onAutoOpenRef.current = onAutoOpen;
  const autoOpenedRef = useRef('');

  useEffect(() => {
    let cancelled = false;
    const unsubscribe = subscribeUpdate((state) => {
      if (cancelled) return;
      const data = state.data;
      if (data?.updateAvailable) {
        setUpdateInfo(data);
        const key = `${state.url || ''}|${data.serverVersion || ''}`;
        if (typeof onAutoOpenRef.current === 'function' && autoOpenedRef.current !== key) {
          autoOpenedRef.current = key;
          onAutoOpenRef.current(data);
        }
      } else {
        setUpdateInfo(null);
      }
    });
    // Pemilik cek update saat mount (StrictMode tetap satu request karena dedupe).
    checkForUpdate();
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  if (!updateInfo) return null;

  return (
    <div
      onClick={onOpenModal}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '0.5rem',
        padding: '0.35rem 0.85rem',
        background: 'rgba(255, 154, 84, 0.15)',
        border: '1px solid var(--accent)',
        borderRadius: '20px',
        color: 'var(--accent)',
        fontSize: '0.82rem',
        fontWeight: 600,
        cursor: 'pointer',
      }}
      title="Klik untuk membuka jendela pembaruan"
    >
      <span>Versi Baru Tersedia: v{updateInfo.serverVersion}</span>
      <span style={{ textDecoration: 'underline' }}>Perbarui Sekarang &rarr;</span>
    </div>
  );
}
