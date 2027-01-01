import { errorMessage } from '@/api/client'
import { FormError, SelectField } from '@/components/ui/Field'

import { useCurrencies, useFinanceSettings, useUpdateFinanceSettings } from './api'

export function SettingsTab() {
  const settings = useFinanceSettings()
  const currencies = useCurrencies()
  const update = useUpdateFinanceSettings()
  return (
    <div className="flex max-w-sm flex-col gap-4">
      <FormError message={update.isError ? errorMessage(update.error) : null} />
      <SelectField
        label="Base currency"
        hint="Totals and graphs are converted to this currency at central-bank reference rates (via Frankfurter)."
        value={settings.data?.base_currency ?? 'EUR'}
        disabled={!settings.data || update.isPending}
        onChange={(e) => update.mutate({ base_currency: e.target.value })}
      >
        {(currencies.data ?? [settings.data?.base_currency ?? 'EUR']).map((c) => (
          <option key={c} value={c}>
            {c}
          </option>
        ))}
      </SelectField>
    </div>
  )
}
