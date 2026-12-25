import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../api/AuthContext'
import FileAccessBadges, { LABELS as ACCESS_LABELS } from '../components/FileAccessBadges'
import Banner from '../components/Banner'

const fmtINR = (n) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(n)

export default function Pricing() {
  const { me } = useAuth()
  const navigate = useNavigate()
  const [plans, setPlans] = useState([])
  const [cycle, setCycle] = useState('monthly')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyKey, setBusyKey] = useState('')

  useEffect(() => {
    api
      .plans()
      .then(setPlans)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const currentPlanId = me?.organization?.plan?.id

  async function handleChoose(plan) {
    setError('')
    if (!me?.authenticated) {
      navigate('/login?next=/pricing')
      return
    }
    if (!me.is_org_owner) {
      setError('Only the organization owner can change the subscription plan.')
      return
    }
    if (plan.is_free) {
      setBusyKey(plan.key)
      try {
        await api.modifySubscription(plan.key, cycle)
        navigate('/billing')
      } catch (e) {
        setError(e.message)
      } finally {
        setBusyKey('')
      }
      return
    }
    navigate(`/checkout/${plan.key}/${cycle}`)
  }

  return (
    <div className="page">
      <div className="page-head">
        <h1>Plans built around case volume</h1>
        <p className="page-sub">
          Every plan is priced by how many active cases your organization runs, billed monthly or
          yearly. Admins can adjust pricing, case limits, and which file formats each plan unlocks
          at any time from Manage Plans.
        </p>
      </div>

      <div className="cycle-toggle" role="group" aria-label="Billing cycle">
        <button type="button" className={cycle === 'monthly' ? 'active' : ''} aria-pressed={cycle === 'monthly'} onClick={() => setCycle('monthly')}>
          Monthly
        </button>
        <button type="button" className={cycle === 'yearly' ? 'active' : ''} aria-pressed={cycle === 'yearly'} onClick={() => setCycle('yearly')}>
          Yearly
          <span className="save-tag">save vs monthly</span>
        </button>
      </div>

      <Banner kind="danger" onClose={() => setError('')}>
        {error}
      </Banner>

      {loading ? (
        <div className="loading">Loading plans…</div>
      ) : (
        <div className="plan-grid">
          {plans.map((plan) => {
            const price = cycle === 'yearly' ? plan.yearly_price_inr : plan.monthly_price_inr
            const isCurrent = currentPlanId === plan.id
            return (
              <div key={plan.id} className={`plan-card ${isCurrent ? 'current' : ''}`}>
                {isCurrent && (
                  <div className="plan-badge">
                    Current plan
                  </div>
                )}
                <h2>{plan.name}</h2>
                <p className="plan-tagline">{plan.tagline}</p>
                <div className="plan-price">
                  {plan.is_free ? (
                    <span className="amount">Free</span>
                  ) : (
                    <>
                      <span className="amount">{fmtINR(price)}</span>
                      <span className="period">/{cycle === 'yearly' ? 'yr' : 'mo'}</span>
                    </>
                  )}
                </div>
                <div className="plan-cases">
                  {plan.max_cases === 0 ? (
                    'Unlimited cases'
                  ) : cycle === 'yearly' ? (
                    <>
                      Up to {plan.max_cases_yearly} active case{plan.max_cases_yearly === 1 ? '' : 's'}
                      {plan.yearly_case_bonus > 0 && (
                        <span className="save-tag"> +{plan.yearly_case_bonus} yearly bonus</span>
                      )}
                    </>
                  ) : (
                    <>
                      Up to {plan.max_cases} active case{plan.max_cases === 1 ? '' : 's'}
                      {plan.yearly_case_bonus > 0 && (
                        <span className="plan-hint"> ({plan.max_cases_yearly} on yearly billing)</span>
                      )}
                    </>
                  )}
                  <br />
                  {plan.max_evidence_per_case === 0
                    ? 'Unlimited evidence per case'
                    : `${plan.max_evidence_per_case} evidence file${plan.max_evidence_per_case === 1 ? '' : 's'}/case`}
                </div>

                <ul className="plan-features">
                  {plan.features.map((f) => (
                    <li key={f}>{f}</li>
                  ))}
                  {plan.features.length === 0 && <li className="muted">Core case tracking only</li>}
                </ul>

                <FileAccessBadges fileAccess={plan.file_access} />

                <button
                  className={`btn ${isCurrent ? 'btn-ghost' : 'btn-primary'} btn-block`}
                  disabled={isCurrent || busyKey === plan.key}
                  onClick={() => handleChoose(plan)}
                >
                  {isCurrent ? 'Current plan' : busyKey === plan.key ? 'Please wait…' : plan.is_free ? 'Switch to Free' : 'Choose plan'}
                </button>
              </div>
            )
          })}
        </div>
      )}

      {!loading && plans.length > 0 && (
        <section className="section-gap" aria-labelledby="compare-title">
          <h2 id="compare-title" className="section-title" style={{ marginTop: 0 }}>
            Compare plans
          </h2>
          <div className="table-wrap" role="region" aria-label="Plan comparison" tabIndex={0}>
            <table className="table compare-table">
              <thead>
                <tr>
                  <th scope="col">Plan limits &amp; access</th>
                  {plans.map((plan) => (
                    <th scope="col" key={plan.id} className={currentPlanId === plan.id ? 'is-current' : ''}>
                      {plan.name}
                      {currentPlanId === plan.id && <span className="compare-current"> · Current</span>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Active cases ({cycle})</th>
                  {plans.map((plan) => (
                    <td key={plan.id}>
                      {plan.max_cases === 0 ? 'Unlimited' : cycle === 'yearly' ? plan.max_cases_yearly : plan.max_cases}
                    </td>
                  ))}
                </tr>
                <tr>
                  <th scope="row">Evidence files per case</th>
                  {plans.map((plan) => (
                    <td key={plan.id}>{plan.max_evidence_per_case === 0 ? 'Unlimited' : plan.max_evidence_per_case}</td>
                  ))}
                </tr>
                {Object.entries(ACCESS_LABELS).map(([key, label]) => (
                  <tr key={key}>
                    <th scope="row">{label}</th>
                    {plans.map((plan) => {
                      const on = !!plan.file_access?.[key]
                      return (
                        <td key={plan.id}>
                          <span className={`compare-flag ${on ? 'on' : 'off'}`}>
                            <span aria-hidden="true">{on ? '✓' : '–'}</span>
                            <span className="sr-only">{on ? 'Included' : 'Not included'}</span>
                          </span>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
