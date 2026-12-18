import React, { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { loginRole, registerAccount } from '../services/api';
import { useAppStore } from '../stores/useAppStore';
import { ROLE_DEFAULT_PAGES } from '../utils/roles';

interface AuthFormProps {
  onSuccess?: () => void;
  submitLoginLabel?: string;
}

export const SignInForm: React.FC<AuthFormProps> = ({
  onSuccess,
  submitLoginLabel = 'Sign In',
}) => {
  const { t } = useTranslation();
  const { setAuth, setActivePage } = useAppStore();
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setErr(null);
    try {
      const res = await loginRole(identifier, password);
      setAuth(res.access_token, res.user, res.refresh_token, res.expires_in);
      setPassword('');
      setActivePage(ROLE_DEFAULT_PAGES[res.user.role] || 'overview');
      onSuccess?.();
    } catch (e: any) {
      setErr(e.message || 'Invalid credentials');
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3.5">
      {err && <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{err}</div>}
      <div>
        <label className="block text-xs font-medium text-[#322F37] mb-1">{t('authentication.usernameOrEmail')}</label>
        <input
          required
          value={identifier}
          onChange={(e) => setIdentifier(e.target.value)}
          className="w-full px-3 py-2 border border-[#E4D8DF] rounded-xl text-sm"
          placeholder="policymaker or email@aquasentinel.gov.in"
        />
      </div>
      <div>
        <label className="block text-xs font-medium text-[#322F37] mb-1">{t('authentication.password')}</label>
        <div className="relative">
          <input
            required
            type={showPw ? 'text' : 'password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full px-3 py-2 border border-[#E4D8DF] rounded-xl text-sm pe-9"
            placeholder={t('authentication.password')}
          />
          <button
            type="button"
            onClick={() => setShowPw((v) => !v)}
            className="absolute inset-inline-end-2.5 top-2.5 text-[#8C858E] hover:text-[#111116]"
            style={{ insetInlineEnd: '0.625rem' }}
            title="Toggle password visibility"
          >
            {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        </div>
      </div>
      <button
        type="submit"
        disabled={loading}
        className="w-full py-2.5 rounded-2xl livo-gradient-btn text-sm font-semibold disabled:opacity-50"
      >
        {loading ? 'Signing in...' : submitLoginLabel}
      </button>
    </form>
  );
};

export const RegisterForm: React.FC<AuthFormProps> = ({ onSuccess }) => {
  const { setAuth, setActivePage } = useAppStore();
  const [regUsername, setRegUsername] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regFullName, setRegFullName] = useState('');
  const [regRole, setRegRole] = useState<'researcher' | 'water_manager' | 'field_officer' | 'drought_detection'>('researcher');
  const [regDistrict, setRegDistrict] = useState('Nagpur');
  const [regLang, setRegLang] = useState('en');
  const [regPassword, setRegPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const hasLen = regPassword.length >= 8;
  const hasUpper = /[A-Z]/.test(regPassword);
  const hasLower = /[a-z]/.test(regPassword);
  const hasDigit = /[0-9]/.test(regPassword);
  const pwValid = hasLen && hasUpper && hasLower && hasDigit;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!pwValid) {
      setErr('Password needs 8+ characters with uppercase, lowercase, and a number.');
      return;
    }
    setLoading(true);
    setErr(null);
    try {
      const res = await registerAccount({
        username: regUsername,
        email: regEmail,
        full_name: regFullName,
        password: regPassword,
        role: regRole,
        district: regDistrict,
        preferred_language: regLang,
      });
      setAuth(res.access_token, res.user, res.refresh_token, res.expires_in);
      setRegPassword('');
      setActivePage(ROLE_DEFAULT_PAGES[res.user.role] || 'overview');
      onSuccess?.();
    } catch (e: any) {
      setErr(e.message || 'Registration failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3 text-xs">
      {err && <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{err}</div>}
      <div className="grid grid-cols-2 gap-2.5">
        <div>
          <label className="block text-slate-700 font-medium mb-1">Full Name</label>
          <input
            required
            value={regFullName}
            onChange={(e) => setRegFullName(e.target.value)}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
            placeholder="Dr. Priya Kulkarni"
          />
        </div>
        <div>
          <label className="block text-slate-700 font-medium mb-1">Username</label>
          <input
            required
            value={regUsername}
            onChange={(e) => setRegUsername(e.target.value)}
            className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
            placeholder="pkulkarni"
          />
        </div>
      </div>

      <div>
        <label className="block text-slate-700 font-medium mb-1">Official Email</label>
        <input
          required
          type="email"
          value={regEmail}
          onChange={(e) => setRegEmail(e.target.value)}
          className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
          placeholder="priya@cgwb.gov.in"
        />
      </div>

      <div className="grid grid-cols-3 gap-2">
        <div>
          <label className="block text-slate-700 font-medium mb-1">Role</label>
          <select
            value={regRole}
            onChange={(e) => setRegRole(e.target.value as any)}
            className="w-full px-2 py-1.5 border border-slate-300 rounded-lg bg-white"
          >
            <option value="researcher">Researcher</option>
            <option value="water_manager">Water Manager</option>
            <option value="field_officer">Field Officer</option>
            <option value="drought_detection">Drought Detection</option>
          </select>
        </div>
        <div>
          <label className="block text-slate-700 font-medium mb-1">District</label>
          <input
            value={regDistrict}
            onChange={(e) => setRegDistrict(e.target.value)}
            className="w-full px-2 py-1.5 border border-slate-300 rounded-lg bg-white"
          />
        </div>
        <div>
          <label className="block text-slate-700 font-medium mb-1">Language</label>
          <select
            value={regLang}
            onChange={(e) => setRegLang(e.target.value)}
            className="w-full px-2 py-1.5 border border-slate-300 rounded-lg bg-white"
          >
            <option value="en">English</option>
            <option value="mr">Marathi</option>
            <option value="hi">Hindi</option>
          </select>
        </div>
      </div>

      <div>
        <label className="block text-slate-700 font-medium mb-1">Password</label>
        <input
          required
          type="password"
          value={regPassword}
          onChange={(e) => setRegPassword(e.target.value)}
          className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
          placeholder="8+ chars (Aa-Zz, 0-9)"
        />
        <div className="grid grid-cols-2 gap-1 mt-1.5 text-[10px]">
          <span className={hasLen ? 'text-teal-700 font-medium' : 'text-slate-400'}>• 8+ characters</span>
          <span className={hasUpper ? 'text-teal-700 font-medium' : 'text-slate-400'}>• Uppercase letter</span>
          <span className={hasLower ? 'text-teal-700 font-medium' : 'text-slate-400'}>• Lowercase letter</span>
          <span className={hasDigit ? 'text-teal-700 font-medium' : 'text-slate-400'}>• Number (0–9)</span>
        </div>
      </div>

      <button
        type="submit"
        disabled={loading}
        className="w-full py-2.5 rounded-2xl livo-gradient-btn font-semibold disabled:opacity-50"
      >
        {loading ? 'Creating account...' : 'Create Account'}
      </button>
    </form>
  );
};
