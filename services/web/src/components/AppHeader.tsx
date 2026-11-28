import { Avatar, Badge, Button, Card, ToolbarButton } from '@fluentui/react-components'
import {
  AlertRegular,
  ChatRegular,
  ChevronDownRegular,
  HatGraduationRegular,
  LocationRegular,
  SignOutRegular,
} from '@fluentui/react-icons'
import { useLocationContext } from '../context/LocationContext'
import type { NotificationItem, User } from '../types/entities'

const PRIMARY_NAV_ITEMS = [
  { path: '/', label: 'Home' },
  { path: '/mess', label: 'Mess Menu' },
  { path: '/hostels', label: 'Find Rooms' },
  { path: '/roommates', label: 'Find Roommates' },
  { path: '/marketplace', label: 'Marketplace' },
  { path: '/bookings', label: 'My Bookings' },
]

export function AppHeader({
  path,
  user,
  notifications,
  unreadCount,
  notifOpen,
  mobileNavOpen,
  onToggleMobileNav,
  onNavigate,
  onToggleNotif,
  onMarkAllRead,
  onMarkRead,
  onSignOut,
}: {
  path: string
  user: User | null
  notifications: NotificationItem[]
  unreadCount: number
  notifOpen: boolean
  mobileNavOpen: boolean
  onToggleMobileNav: () => void
  onNavigate: (target: string) => void
  onToggleNotif: () => void
  onMarkAllRead: () => void
  onMarkRead: (id: string, link?: string) => void
  onSignOut: () => void
}) {
  const { location, openModal } = useLocationContext()

  const initials =
    user?.name
      ?.split(' ')
      .map((part) => part[0])
      .join('')
      .slice(0, 2)
      .toUpperCase() ?? 'ST'

  const roleLabel =
    user?.role === 'hostel_owner'
      ? 'Room owner'
      : user?.role === 'mess_owner'
        ? 'Mess owner'
        : user?.role === 'admin'
          ? 'Admin'
          : user?.role === 'seller'
            ? 'Seller'
            : 'Student'

  return (
    <header className="app-header">
      <div className="app-header__top">
        <div className="app-header__left">
          <button
            type="button"
            className="mobile-menu-btn"
            aria-label="Open navigation menu"
            aria-expanded={mobileNavOpen}
            onClick={onToggleMobileNav}
          >
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M3 5.5H17M3 10H17M3 14.5H17" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
            </svg>
          </button>

          <button type="button" className="brand" onClick={() => onNavigate('/')}>
            <span className="brand-mark">
              <HatGraduationRegular />
            </span>
            <span className="brand-text">
              <span>StudentHub</span>
              <small>Campus Living</small>
            </span>
          </button>

          <button
            type="button"
            className="header-location-btn"
            onClick={openModal}
            aria-label={`Deliver to ${location.label}. Change location`}
          >
            <span className="header-location-btn__pin">
              <LocationRegular />
            </span>
            <span className="header-location-btn__copy">
              <span className="header-location-btn__eyebrow">Deliver to</span>
              <strong className="header-location-btn__value">{location.label}</strong>
            </span>
            <span className="header-location-btn__action">
              <span>Change</span>
              <ChevronDownRegular />
            </span>
          </button>
        </div>

        <nav className="header-primary-nav" aria-label="Primary navigation">
          {PRIMARY_NAV_ITEMS.map((item) => {
            const active = path === item.path
            return (
              <button
                type="button"
                key={item.path}
                className={`header-nav-link ${active ? 'header-nav-link--active' : ''}`}
                aria-current={active ? 'page' : undefined}
                onClick={() => onNavigate(item.path)}
              >
                {item.label}
              </button>
            )
          })}
        </nav>

        <div className="app-header__right">
          <div className="notif-wrapper">
            <ToolbarButton
              aria-label="Notifications"
              className="header-icon-btn"
              icon={<AlertRegular />}
              onClick={onToggleNotif}
            />
            {unreadCount > 0 && <span className="notif-dot">{unreadCount}</span>}
            {notifOpen && (
              <Card className="notif-popover">
                <div className="section-heading">
                  <strong>Notifications</strong>
                  <Button size="small" appearance="subtle" onClick={onMarkAllRead}>
                    Mark all read
                  </Button>
                </div>
                {notifications.length === 0 ? (
                  <p className="eyebrow">No notifications yet.</p>
                ) : (
                  <div className="notif-list">
                    {notifications.slice(0, 8).map((n) => (
                      <button
                        type="button"
                        key={n.id}
                        className={`notif-item ${n.isRead ? 'read' : 'unread'}`}
                        onClick={() => onMarkRead(n.id, n.link)}
                      >
                        <strong>{n.title}</strong>
                        <span>{n.message}</span>
                      </button>
                    ))}
                  </div>
                )}
              </Card>
            )}
          </div>

          <ToolbarButton
            aria-label="Messages"
            className="header-icon-btn"
            icon={<ChatRegular />}
            onClick={() => onNavigate('/messages')}
          />

          <button
            type="button"
            className="header-profile-pill"
            onClick={() => onNavigate('/profile')}
            aria-label="Open profile"
          >
            <Avatar name={user?.name ?? 'Student'} initials={initials} size={32} />
            <div className="user-identity">
              <span className="user-name">{user?.name ?? 'Student'}</span>
              <Badge appearance="tint" color="success" size="small">
                {roleLabel}
              </Badge>
            </div>
          </button>

          <ToolbarButton
            aria-label="Sign out"
            className="header-icon-btn"
            icon={<SignOutRegular />}
            onClick={onSignOut}
          />
        </div>
      </div>

      {/* Mobile easy-access location strip */}
      <div className="header-mobile-location-bar">
        <button type="button" className="header-mobile-location-trigger" onClick={openModal}>
          <LocationRegular />
          <span className="header-mobile-location-trigger__label">
            Deliver to <strong>{location.label}</strong>
          </span>
          <span className="header-mobile-location-trigger__cta">Change Location</span>
        </button>
      </div>
    </header>
  )
}
