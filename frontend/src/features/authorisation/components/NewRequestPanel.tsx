import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

import { Button } from '@/components/common/Button'
import { Input } from '@/components/common/Input'
import { useAuthorisationTemplates, useStartRequest } from '@/features/authorisation/hooks'
import { friendlyError, isForbidden } from '@/lib/api-errors'

const CODE_PATTERN = /^[A-Za-z][A-Za-z0-9_]*$/

/**
 * Start an approval by hand. Until the Jobs feature exists this is how a
 * request is created; later the job screen will start requests itself.
 */
export function NewRequestPanel({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const templates = useAuthorisationTemplates()
  const start = useStartRequest()
  // Without READ on templates, fall back to typing the code.
  const canListTemplates = !isForbidden(templates.error)

  const [templateCode, setTemplateCode] = useState('')
  const [entityType, setEntityType] = useState('JOB')
  const [entityId, setEntityId] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!templateCode.trim()) next.template = 'Choose a template'
    if (!CODE_PATTERN.test(entityType.trim())) next.entityType = 'Use letters, digits and _ (e.g. JOB)'
    if (!entityId.trim()) next.entityId = 'Enter the record id'
    setErrors(next)
    if (Object.keys(next).length > 0) return
    start.mutate(
      { template_code: templateCode.trim(), entity_type: entityType.trim(), entity_id: entityId.trim() },
      { onSuccess: (request) => navigate(`/approvals/${request.id}`) },
    )
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label="New approval request"
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-5"
    >
      <div>
        <h2 className="text-base font-semibold text-slate-900">New approval request</h2>
        <p className="mt-1 text-sm text-slate-500">
          The record goes through the template's steps in order. Until jobs can start approvals themselves, start one here.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        {canListTemplates ? (
          <div className="space-y-1.5">
            <label htmlFor="new-request-template" className="block text-sm font-medium text-slate-700">
              Template
            </label>
            <select
              id="new-request-template"
              value={templateCode}
              onChange={(event) => setTemplateCode(event.target.value)}
              aria-invalid={errors.template ? true : undefined}
              aria-describedby={errors.template ? 'new-request-template-error' : undefined}
              className="block h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none"
            >
              <option value="">{templates.isPending ? 'Loading…' : 'Select a template…'}</option>
              {(templates.data ?? []).map((template) => (
                <option key={template.id} value={template.code} disabled={template.steps.length === 0}>
                  {template.code}
                  {template.steps.length === 0 ? ' (no steps)' : ` (${template.steps.length} steps)`}
                </option>
              ))}
            </select>
            {errors.template && (
              <p id="new-request-template-error" className="text-sm text-red-600">
                {errors.template}
              </p>
            )}
          </div>
        ) : (
          <Input
            label="Template code"
            value={templateCode}
            onChange={(event) => setTemplateCode(event.target.value)}
            placeholder="e.g. JOB_PUBLISH"
            error={errors.template}
          />
        )}
        <Input
          label="Record type"
          value={entityType}
          onChange={(event) => setEntityType(event.target.value)}
          placeholder="e.g. JOB"
          error={errors.entityType}
        />
        <Input
          label="Record id"
          value={entityId}
          onChange={(event) => setEntityId(event.target.value)}
          placeholder="e.g. 42"
          error={errors.entityId}
        />
      </div>

      {start.isError && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {friendlyError(start.error, 'start approval requests')}
        </p>
      )}

      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          Close
        </Button>
        <Button type="submit" isLoading={start.isPending}>
          Start approval
        </Button>
      </div>
    </form>
  )
}
