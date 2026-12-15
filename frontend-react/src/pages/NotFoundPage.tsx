import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowUpRight } from 'lucide-react';
import { StatePage } from '../components/ui/StatePage';

export function NotFoundPage() {
  return (
    <StatePage
      kicker="404 / Archive miss"
      code="404"
      title={<>This page slipped{' '}<br /><span className="dim">the archive.</span></>}
      copy="The link is broken, private, or never existed. Nothing is lost — the studio is still here."
      actions={<>
        <Link className="btn btn-solid" to="/">Back to AuthoGraph <span className="orb"><ArrowUpRight size={11} /></span></Link>
        <Link className="btn" to="/studio"><ArrowLeft size={13} /> Open the studio</Link>
      </>}
      meta="AuthoGraph / Not found"
    />
  );
}
