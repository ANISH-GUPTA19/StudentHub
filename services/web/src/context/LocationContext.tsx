import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

export interface StudentLocation {
  label: string
  subtitle: string
  source: 'default' | 'search' | 'suggestion' | 'geolocation' | 'saved'
  updatedAt: string
}

export interface LocationSuggestion {
  label: string
  subtitle: string
  category: string
}

export const LOCATION_SUGGESTIONS: LocationSuggestion[] = [
  { label: 'Gurugram, Haryana', subtitle: 'NCR Student & Tech Hub', category: 'City' },
  { label: 'Sector 14, Gurugram', subtitle: 'Gurugram, Haryana · Residential & PG Belt', category: 'Area' },
  { label: 'Sector 15, Gurugram', subtitle: 'Gurugram, Haryana · Part I & II', category: 'Area' },
  { label: 'DLF Phase 3, Gurugram', subtitle: 'Gurugram, Haryana · Near Moulsari Ave', category: 'Area' },
  { label: 'Cyber City, Gurugram', subtitle: 'DLF Phase 2, Gurugram, Haryana', category: 'Campus / Hub' },
  { label: 'MG Road, Gurugram', subtitle: 'Gurugram, Haryana · Metro Corridor', category: 'Area' },
  { label: 'AITD Kanpur, Uttar Pradesh', subtitle: 'Ambedkar Institute of Technology, Kanpur', category: 'Campus' },
  { label: 'IIT Kanpur, Kalyanpur', subtitle: 'Kalyanpur, Kanpur, Uttar Pradesh', category: 'Campus' },
  { label: 'North Campus, Delhi', subtitle: 'Kamla Nagar & Vishwavidyalaya, Delhi', category: 'Campus' },
  { label: 'Sector 62, Noida', subtitle: 'Institutional Area, Noida, Uttar Pradesh', category: 'Campus' },
  { label: 'Gomti Nagar, Lucknow', subtitle: 'Vibhuti Khand, Lucknow, Uttar Pradesh', category: 'Area' },
  { label: 'Lanka, Varanasi', subtitle: 'BHU Main Gate, Varanasi, Uttar Pradesh', category: 'Campus' },
  { label: 'Koramangala, Bengaluru', subtitle: 'Bengaluru, Karnataka', category: 'Area' },
  { label: 'Powai, Mumbai', subtitle: 'IIT Area, Mumbai, Maharashtra', category: 'Campus' },
]

const STORAGE_KEY = 'studenthub.selectedLocation.v1'
const SAVED_KEY = 'studenthub.savedLocations.v1'
const LEGACY_CAMPUS_KEY = 'studenthub.campus'

const DEFAULT_LOCATION: StudentLocation = {
  label: 'Gurugram, Haryana',
  subtitle: 'Selected campus & delivery area',
  source: 'default',
  updatedAt: new Date().toISOString(),
}

function loadInitialLocation(): StudentLocation {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<StudentLocation>
      if (parsed.label && typeof parsed.label === 'string') {
        return {
          label: parsed.label,
          subtitle: parsed.subtitle || 'Selected campus & delivery area',
          source: parsed.source || 'saved',
          updatedAt: parsed.updatedAt || new Date().toISOString(),
        }
      }
    }
    const legacy = window.localStorage.getItem(LEGACY_CAMPUS_KEY)
    if (legacy && legacy.trim()) {
      return {
        label: legacy.trim(),
        subtitle: 'Campus preference',
        source: 'default',
        updatedAt: new Date().toISOString(),
      }
    }
  } catch {
    // ignore storage read error
  }
  return DEFAULT_LOCATION
}

function loadSavedLocations(): StudentLocation[] {
  try {
    const raw = window.localStorage.getItem(SAVED_KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      if (Array.isArray(parsed)) return parsed
    }
  } catch {
    // ignore
  }
  return []
}

interface LocationContextValue {
  location: StudentLocation
  savedLocations: StudentLocation[]
  modalOpen: boolean
  openModal: () => void
  closeModal: () => void
  selectLocation: (
    input: { label: string; subtitle?: string; source?: StudentLocation['source'] },
    options?: { saveAddress?: boolean; silentToast?: boolean },
  ) => { ok: boolean; error?: string }
  removeSavedLocation: (label: string) => void
}

const LocationContext = createContext<LocationContextValue | null>(null)

export function validateLocationInput(raw: string): { valid: boolean; cleaned: string; error?: string } {
  const cleaned = raw.trim().replace(/\s+/g, ' ')
  if (!cleaned) {
    return { valid: false, cleaned: '', error: 'Please enter a city, area, hostel, college, or address.' }
  }
  if (cleaned.length < 2) {
    return { valid: false, cleaned, error: 'Location must be at least 2 characters long.' }
  }
  if (/^[^a-zA-Z0-9]+$/.test(cleaned)) {
    return { valid: false, cleaned, error: 'Please enter a valid city, locality, or address name.' }
  }
  return { valid: true, cleaned }
}

export function LocationProvider({ children }: { children: ReactNode }) {
  const [location, setLocation] = useState<StudentLocation>(loadInitialLocation)
  const [savedLocations, setSavedLocations] = useState<StudentLocation[]>(loadSavedLocations)
  const [modalOpen, setModalOpen] = useState(false)

  const openModal = useCallback(() => setModalOpen(true), [])
  const closeModal = useCallback(() => setModalOpen(false), [])

  const selectLocation = useCallback(
    (
      input: { label: string; subtitle?: string; source?: StudentLocation['source'] },
      options?: { saveAddress?: boolean; silentToast?: boolean },
    ) => {
      const check = validateLocationInput(input.label)
      if (!check.valid) {
        return { ok: false, error: check.error }
      }

      const next: StudentLocation = {
        label: check.cleaned,
        subtitle: input.subtitle?.trim() || 'Selected delivery & campus area',
        source: input.source ?? 'search',
        updatedAt: new Date().toISOString(),
      }

      setLocation(next)
      try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
        window.localStorage.setItem(LEGACY_CAMPUS_KEY, next.label)
      } catch {
        // ignore quota errors
      }

      if (options?.saveAddress) {
        setSavedLocations((prev) => {
          const filtered = prev.filter((item) => item.label.toLowerCase() !== next.label.toLowerCase())
          const updated = [{ ...next, source: 'saved' as const }, ...filtered].slice(0, 6)
          try {
            window.localStorage.setItem(SAVED_KEY, JSON.stringify(updated))
          } catch {
            // ignore
          }
          return updated
        })
      }

      if (!options?.silentToast) {
        window.dispatchEvent(
          new CustomEvent('studenthub-thank', {
            detail: `Location updated successfully! Deliver to ${next.label}`,
          }),
        )
      }

      return { ok: true }
    },
    [],
  )

  const removeSavedLocation = useCallback((label: string) => {
    setSavedLocations((prev) => {
      const updated = prev.filter((item) => item.label.toLowerCase() !== label.toLowerCase())
      try {
        window.localStorage.setItem(SAVED_KEY, JSON.stringify(updated))
      } catch {
        // ignore
      }
      return updated
    })
  }, [])

  const value = useMemo<LocationContextValue>(
    () => ({
      location,
      savedLocations,
      modalOpen,
      openModal,
      closeModal,
      selectLocation,
      removeSavedLocation,
    }),
    [location, savedLocations, modalOpen, openModal, closeModal, selectLocation, removeSavedLocation],
  )

  return <LocationContext.Provider value={value}>{children}</LocationContext.Provider>
}

export function useLocationContext(): LocationContextValue {
  const ctx = useContext(LocationContext)
  if (!ctx) throw new Error('useLocationContext must be used inside LocationProvider')
  return ctx
}
