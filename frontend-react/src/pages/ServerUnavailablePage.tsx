import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, RefreshCw } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { StatePage } from '../components/ui/StatePage';

export function ServerUnavailablePage() {
  const { refreshUser } = useAuth();
  const [online, setOnline] = useState(() => typeof navigator === 'undefined' ? true : navigator.onLine);
  const [retrying, setRetrying] = useState(false);

  const retry = async () => {
    setRetrying(true);
    try {
      await refreshUser();
    } finally {
      setRetrying(false);
    }
  };

  useEffect(() => {
    const handleOnline = () => { setOnline(true); void retry(); };
    const handleOffline = () => setOnline(false);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  return (
    <StatePage
      kicker={online ? '503 / Service unavailable' : 'Offline / Connection lost'}
      code={online ? '503' : 'OFF'}
      title={online ? <>The studio is taking{' '}<br /><span className="dim">a moment.</span></> : <>You&rsquo;re offline.{' '}<br /><span className="dim">The work is safe.</span></>}
      copy={online
        ? 'The server is not responding right now. This is usually brief. Your drafts and credits are stored safely.'
        : 'Your connection dropped. Check your network and we will reconnect automatically, or try again below.'}
      actions={<>
        <button className="btn btn-solid" type="button" onClick={retry} disabled={retrying}>
          {retrying ? <RefreshCw size={13} className="animate-spin" /> : <RefreshCw size={13} />}
          {retrying ? 'Reconnecting…' : 'Try again'}
        </button>
        <Link className="btn" to="/"><ArrowLeft size={13} /> Back to home</Link>
      </>}
      meta={online ? 'AuthoGraph / Service unavailable' : 'AuthoGraph / Offline'}
    />
  );
}

export function ServerErrorFallback() {
  return (
    <StatePage
      kicker="500 / Unexpected error"
      code="500"
      title={<>Something interrupted{' '}<br /><span className="dim">this page.</span></>}
      copy="An unexpected error stopped this view. Your saved work is not affected. Reload the page to continue."
      actions={<>
        <button className="btn btn-solid" type="button" onClick={() => window.location.reload()}>
          <RefreshCw size={13} /> Reload page
        </button>
        <Link className="btn" to="/"><ArrowLeft size={13} /> Back to home</Link>
      </>}
      meta="AuthoGraph / Error"
    />
  );
}
