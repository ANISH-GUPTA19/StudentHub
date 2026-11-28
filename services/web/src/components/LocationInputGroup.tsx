import { Field, Input } from '@fluentui/react-components'

export interface LocationFieldsValue {
  city: string
  locality: string
  address: string
  landmark: string
  pinCode: string
}

const CITY_SUGGESTIONS = [
  'Agra',
  'Bengaluru',
  'Chandigarh',
  'Delhi',
  'Gorakhpur',
  'Hyderabad',
  'Jaipur',
  'Kanpur',
  'Kolkata',
  'Lucknow',
  'Mumbai',
  'Noida',
  'Prayagraj',
  'Pune',
  'Varanasi',
]

export function LocationInputGroup({
  value,
  onChange,
  mode = 'search',
  onSubmitSearch,
}: {
  value: LocationFieldsValue
  onChange: (next: LocationFieldsValue) => void
  mode?: 'search' | 'create'
  onSubmitSearch?: () => void
}) {
  const listId = mode === 'create' ? 'sh-city-list-create' : 'sh-city-list-search'

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Enter' && onSubmitSearch) {
      event.preventDefault()
      onSubmitSearch()
    }
  }

  return (
    <div className={`location-input-group location-input-group--${mode}`}>
      <datalist id={listId}>
        {CITY_SUGGESTIONS.map((city) => (
          <option key={city} value={city} />
        ))}
      </datalist>

      <Field label="City">
        <Input
          list={listId}
          value={value.city}
          onChange={(_, d) => onChange({ ...value, city: d.value })}
          onKeyDown={handleKeyDown}
          placeholder="e.g. Kanpur, Delhi, Bengaluru, Agra..."
        />
      </Field>

      <Field label="Locality / Area">
        <Input
          value={value.locality}
          onChange={(_, d) => onChange({ ...value, locality: d.value })}
          onKeyDown={handleKeyDown}
          placeholder="e.g. Kalyanpur, Saket, Koramangala"
        />
      </Field>

      <Field label="Full Address">
        <Input
          value={value.address}
          onChange={(_, d) => onChange({ ...value, address: d.value })}
          onKeyDown={handleKeyDown}
          placeholder="e.g. 42 GT Road, Kalyanpur, Kanpur"
        />
      </Field>

      <div className="location-input-group__optional">
        <Field label="Landmark (optional)">
          <Input
            value={value.landmark}
            onChange={(_, d) => onChange({ ...value, landmark: d.value })}
            onKeyDown={handleKeyDown}
            placeholder="e.g. Near IIT Gate"
          />
        </Field>
        <Field label="PIN Code (optional)">
          <Input
            value={value.pinCode}
            maxLength={6}
            onChange={(_, d) => onChange({ ...value, pinCode: d.value.replace(/[^\d]/g, '') })}
            onKeyDown={handleKeyDown}
            placeholder="208016"
          />
        </Field>
      </div>
    </div>
  )
}
