import { useEffect, useState } from 'react'
import { LocationRegular } from '@fluentui/react-icons'
import { useLocationContext } from './context/LocationContext'
import { formatLocalDate, formatLocalTime, getLocalTimeZoneName } from './utils/time'

export function LiveCampusWidget() {
  const [now, setNow] = useState(() => new Date())
  const { location, openModal } = useLocationContext()

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  const formatted = formatLocalDate(now)
  const time = formatLocalTime(now, true)
  const timeZone = getLocalTimeZoneName()

  return (
    <section className="live-campus-widget" aria-label="Live campus information">
      <div className="live-campus-widget__time">
        <strong>{time}</strong>
        <span>{formatted}</span>
        <small>{timeZone}</small>
      </div>
      <div className="live-campus-widget__location">
        <div className="live-campus-widget__area">
          <span>Active Campus / Delivery Location</span>
          <strong>
            <LocationRegular /> {location.label}
          </strong>
          <small>{location.subtitle}</small>
        </div>
        <button type="button" onClick={openModal}>
          Change Location
        </button>
      </div>
    </section>
  )
}
