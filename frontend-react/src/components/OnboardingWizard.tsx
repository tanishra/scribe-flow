import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import { useAuth, getApiUrl } from '../contexts/AuthContext';
import { User, Briefcase, Info, ArrowRight, MapPin, Loader2 } from 'lucide-react';
import axios from 'axios';

const steps = [
  { id: 'full_name', title: 'What should we call you?', icon: User, placeholder: 'Your full name' },
  { id: 'gender', title: 'Your gender?', icon: Info, options: ['Male', 'Female', 'Non-binary', 'Prefer not to say'] },
  { id: 'profession', title: 'What is your profession?', icon: Briefcase, placeholder: 'e.g. Software Engineer, Student' },
  { id: 'source', title: 'How did you hear about us?', icon: MapPin, options: ['Twitter/X', 'LinkedIn', 'Friend', 'Search Engine', 'Other'] },
];

export function OnboardingWizard({ onComplete }: { onComplete?: () => void }) {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState(0);
  const [data, setData] = useState<any>({ full_name: user?.full_name || '', gender: '', profession: '', source: '' });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const apiUrl = getApiUrl();

  const handleNext = (value?: string) => {
    const fieldId = steps[currentStep].id;
    const nextData = { ...data };
    if (value) nextData[fieldId] = value;
    setData(nextData);
    if (currentStep < steps.length - 1) setCurrentStep((step) => step + 1);
    else finish(nextData);
  };

  const finish = async (finalData: any) => {
    setLoading(true);
    setError('');
    try {
      await axios.patch(`${apiUrl}/api/v1/auth/profile`, { ...finalData, onboarding_completed: true });
      await refreshUser();
      if (onComplete) onComplete();
      else navigate('/studio', { replace: true });
    } catch {
      setError('Could not save your profile. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const stepInfo = steps[currentStep];
  const StepIcon = stepInfo.icon;

  return (
    <div className="onboarding-page">
      <div className="onboarding-top"><span className="mono">AuthoGraph / First article</span><span className="mono">Step {currentStep + 1} / {steps.length}</span></div>
      <div className="onboarding-card" style={{ position: 'relative' }}>
        <div className="onboarding-progress"><i style={{ width: `${((currentStep + 1) / steps.length) * 100}%` }} /></div>
        {loading && <div className="onboarding-loading"><div style={{ textAlign: 'center' }}><Loader2 size={26} className="animate-spin" style={{ margin: '0 auto 12px' }} /><p className="mono">Setting up your studio…</p></div></div>}
        <AnimatePresence mode="wait">
          <motion.div key={currentStep} initial={{ opacity: 0, x: 18 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -18 }} transition={{ duration: .28 }} className="onboarding-body">
            <div className="mono onboarding-step-label">Setup / {stepInfo.id.replace('_', ' ')}</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 10 }}>
              <div style={{ width: 42, height: 42, border: '1px solid var(--line-strong)', borderRadius: '50%', display: 'grid', placeItems: 'center', color: 'var(--ivory)' }}><StepIcon size={17} /></div>
              <h1 className="onboarding-title" style={{ margin: 0 }}>{stepInfo.title}</h1>
            </div>
            {error && <div className="auth-error" style={{ marginBottom: 14 }}>{error}</div>}
            {stepInfo.options ? (
              <div className="onboarding-options">{stepInfo.options.map((option) => <button key={option} className="onboarding-option" onClick={() => handleNext(option)}>{option}</button>)}</div>
            ) : (
              <div className="auth-form">
                <input autoFocus type="text" value={data[stepInfo.id]} onChange={(event) => setData({ ...data, [stepInfo.id]: event.target.value })} placeholder={stepInfo.placeholder} className="input" style={{ fontSize: 16, padding: 15 }} onKeyDown={(event) => event.key === 'Enter' && data[stepInfo.id] && handleNext()} />
                <button disabled={!data[stepInfo.id]} onClick={() => handleNext()} className="btn btn-solid btn-block">{currentStep === steps.length - 1 ? 'Enter the studio' : 'Continue'} <ArrowRight size={15} /></button>
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
      <p className="helper-text" style={{ marginTop: 16, textAlign: 'center', maxWidth: 480 }}>This gives the studio the context it needs for tone, examples and suggestions. You can change it later in your profile.</p>
    </div>
  );
}
