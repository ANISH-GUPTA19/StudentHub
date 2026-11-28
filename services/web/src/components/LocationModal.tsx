import { useEffect, useMemo, useState } from 'react'
import { Button, Checkbox, Input, MessageBar, MessageBarBody } from '@fluentui/react-components'
import {
  BookmarkRegular,
  CheckmarkCircleRegular,
  DismissRegular,
  LocationRegular,
  MyLocationRegular,
  SearchRegular,
} from '@fluentui/react-icons'
import {
  LOCATION_SUGGESTIONS,
  useLocationContext,
  validateLocationInput,
  type LocationSuggestion,
} from '../context/LocationContext'

export function LocationModal() {
  const { location, savedLocations, modalOpen, closeModal, selectLocation, removeSavedLocation } = useLocationContext()
  const [query, setQuery] = useState('')
  const [saveAddress, setSaveAddress] = useState(true)
  const [error, setError] = useState('')
  const [geoState, setGeoState] = useState<'idle' | 'loading' | 'granted' | 'denied' | 'unavailable'>('idle')
  const [geoNote, setGeoNote] = useState('')

  useEffect(() => {
    if (modalOpen) {
      setQuery('')
      setError('')
      setGeoState('idle')
      setGeoNote('')
    }
  }, [modalOpen])

  useEffect(() => {
    if (!modalOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') closeModal()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [modalOpen, closeModal])

  const filteredSuggestions = useMemo<LocationSuggestion[]>(() => {
    const term = query.trim().toLowerCase()
    if (!term) return LOCATION_SUGGESTIONS.slice(0, 7)
    return LOCATION_SUGGESTIONS.filter(
      (item) => item.label.toLowerCase().includes(term) || item.subtitle.toLowerCase().includes(term),
    )
  }, [query])

  if (!modalOpen) return null

  const applySelected = (label: string, subtitle?: string, source: 'search' | 'suggestion' | 'saved' | 'geolocation' = 'search') => {
    const check = validateLocationInput(label)
    if (!check.valid) {
      setError(check.error ?? 'Please enter a valid location.')
      return
    }
    const result = selectLocation(
      { label: check.cleaned, subtitle, source },
      { saveAddress: source !== 'saved' && saveAddress },
    )
    if (!result.ok) {
      setError(result.error ?? 'Please enter a valid location.')
      return
    }
    closeModal()
  }

  const handleUseCurrentLocation = () => {
    setError('')
    setGeoNote('')
    if (!navigator.geolocation) {
      setGeoState('unavailable')
      setGeoNote('Browser geolocation is unavailable on this device. Search or pick an area below.')
      return
    }
    setGeoState('loading')
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const lat = position.coords.latitude.toFixed(3)
        const lon = position.coords.longitude.toFixed(3)
        setGeoState('granted')
        setGeoNote(`Device location permission granted (${lat}°, ${lon}°). Confirm or customize the area name below before applying.`)
        if (!query.trim()) {
          setQuery(`Current Area (${lat}, ${lon})`)
        }
      },
      () => {
        setGeoState('denied')
        setGeoNote('Location permission was declined or timed out. Please enter or choose your city or locality manually.')
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    )
  }

  return (
    <div
      className="sh-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="sh-location-modal-title"
      onClick={closeModal}
    >
      <div className="sh-location-modal" onClick={(e) => e.stopPropagation()}>
        <div className="sh-location-modal__header">
          <div className="sh-location-modal__title-wrap">
            <span className="sh-location-modal__icon">
              <LocationRegular />
            </span>
            <div>
              <h2 id="sh-location-modal-title">Choose your location</h2>
              <p>Select your campus, hostel, or delivery area across StudentHub.</p>
            </div>
          </div>
          <Button appearance="subtle" icon={<DismissRegular />} aria-label="Close location dialog" onClick={closeModal} />
        </div>

        <div className="sh-location-modal__current">
          <div>
            <span className="sh-location-modal__eyebrow">Currently selected</span>
            <strong>{location.label}</strong>
            <small>{location.subtitle}</small>
          </div>
          <span className="sh-location-modal__active-pill">
            <CheckmarkCircleRegular /> Active
          </span>
        </div>

        <div className="sh-location-modal__search-block">
          <label className="sh-location-modal__label" htmlFor="sh-location-search-input">
            Enter your city, area, hostel, college or full address
          </label>
          <div className="sh-location-modal__input-row">
            <Input
              id="sh-location-search-input"
              contentBefore={<SearchRegular />}
              value={query}
              onChange={(_, data) => {
                setQuery(data.value)
                if (error) setError('')
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  applySelected(query, 'Custom entered location', 'search')
                }
              }}
              placeholder="e.g. Sector 14, Gurugram or DLF Phase 3 or IIT Kanpur"
            />
            <Button
              appearance="primary"
              onClick={() => applySelected(query, 'Custom entered location', 'search')}
            >
              Select Location
            </Button>
          </div>

          <div className="sh-location-modal__tools-row">
            <button
              type="button"
              className="sh-geo-btn"
              onClick={handleUseCurrentLocation}
              disabled={geoState === 'loading'}
            >
              <MyLocationRegular />
              <span>{geoState === 'loading' ? 'Detecting browser location…' : 'Use current location'}</span>
            </button>

            <Checkbox
              checked={saveAddress}
              onChange={(_, data) => setSaveAddress(Boolean(data.checked))}
              label="Save to quick addresses"
            />
          </div>

          {error && (
            <MessageBar intent="error">
              <MessageBarBody>{error}</MessageBarBody>
            </MessageBar>
          )}

          {geoNote && (
            <MessageBar intent={geoState === 'granted' ? 'success' : 'warning'}>
              <MessageBarBody>{geoNote}</MessageBarBody>
            </MessageBar>
          )}
        </div>

        {savedLocations.length > 0 && (
          <div className="sh-location-modal__section">
            <div className="sh-location-modal__section-head">
              <span>
                <BookmarkRegular /> Saved addresses
              </span>
              <small>Stored in this browser</small>
            </div>
            <div className="sh-location-saved-grid">
              {savedLocations.map((item) => {
                const isCurrent = item.label.toLowerCase() === location.label.toLowerCase()
                return (
                  <div key={item.label} className={`sh-location-saved-card ${isCurrent ? 'is-selected' : ''}`}>
                    <button
                      type="button"
                      className="sh-location-saved-card__select"
                      onClick={() => applySelected(item.label, item.subtitle, 'saved')}
                    >
                      <strong>{item.label}</strong>
                      <small>{item.subtitle}</small>
                    </button>
                    <button
                      type="button"
                      className="sh-location-saved-card__remove"
                      aria-label={`Remove saved address ${item.label}`}
                      onClick={() => removeSavedLocation(item.label)}
                    >
                      <DismissRegular />
                    </button>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        <div className="sh-location-modal__section">
          <div className="sh-location-modal__section-head">
            <span>{query.trim() ? 'Matching area suggestions' : 'Popular student hubs & areas'}</span>
            <small>Quick suggestions</small>
          </div>
          {filteredSuggestions.length === 0 ? (
            <div className="sh-location-empty-hint">
              No preset suggestion matches “{query.trim()}”. Click <strong>Select Location</strong> above to use this address directly.
            </div>
          ) : (
            <div className="sh-location-suggestions-list">
              {filteredSuggestions.map((item) => (
                <button
                  type="button"
                  key={item.label}
                  className={`sh-location-suggestion-item ${
                    item.label.toLowerCase() === location.label.toLowerCase() ? 'is-selected' : ''
                  }`}
                  onClick={() => applySelected(item.label, item.subtitle, 'suggestion')}
                >
                  <span className="sh-location-suggestion-item__pin">
                    <LocationRegular />
                  </span>
                  <span className="sh-location-suggestion-item__text">
                    <strong>{item.label}</strong>
                    <small>{item.subtitle}</small>
                  </span>
                  <span className="sh-location-suggestion-item__tag">{item.category}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
