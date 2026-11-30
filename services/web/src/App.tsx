import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Avatar,
  Badge,
  Button,
  Card,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Skeleton,
  SkeletonItem,
  Textarea,
} from '@fluentui/react-components'
import {
  AlertRegular,
  BookmarkRegular,
  BuildingRegular,
  CalendarRegular,
  ChatRegular,
  CheckmarkCircleRegular,
  ClockRegular,
  DismissRegular,
  FoodRegular,
  HatGraduationRegular,
  HomeRegular,
  LocationRegular,
  MailRegular,
  PeopleRegular,
  SearchRegular,
  SettingsRegular,
  ShoppingBagRegular,
  StarFilled,
  WalletCreditCardRegular,
} from '@fluentui/react-icons'
import QRCode from 'qrcode'
import { LiveCampusWidget } from './LiveCampusWidget'
import { api } from './api'
import { AIChatWidget } from './components/AIChatWidget'
import { AppHeader } from './components/AppHeader'
import { LocationModal } from './components/LocationModal'
import { MarketplaceView } from './components/MarketplaceView'
import { RoomsView } from './components/RoomsView'
import {
  AdminDashboard,
  BookingsPage,
  OwnerDashboard,
  PaymentsPage,
  ProfilePage,
  SavedListingsPage,
} from './components/StudentPages'
import { LocationProvider, useLocationContext } from './context/LocationContext'
import type {
  Conversation,
  Hostel,
  Listing,
  LivingCombination,
  Meal,
  NotificationItem,
  PaymentRecord,
  ProductOrder,
  RoomBooking,
  Roommate,
  User,
} from './types/entities'
import { runRazorpayFlow } from './utils/razorpay'
import {
  encodeComplaintPayload,
  generateComplaintCode,
  loadLocalComplaints,
  mergeComplaintRecords,
  saveLocalComplaints,
  saveStatusOverride,
  type ComplaintRecord,
  type ComplaintStatus,
} from './utils/complaints'
import {
  FALLBACK_MEAL_IMAGE,
  FALLBACK_PRODUCT_IMAGE,
  FALLBACK_ROOM_IMAGE,
  formatLocalDate,
  formatLocalTime,
  getGreeting,
  handleImageError,
  resolveImageUrl,
} from './utils/time'
import './App.css'

const routes = [
  { path: '/', label: 'Dashboard', section: 'Discover', icon: <HomeRegular /> },
  { path: '/mess', label: 'Mess Menu', section: 'Discover', icon: <FoodRegular /> },
  { path: '/hostels', label: 'Find Rooms', section: 'Discover', icon: <BuildingRegular /> },
  { path: '/roommates', label: 'Find Roommates', section: 'Discover', icon: <PeopleRegular /> },
  { path: '/marketplace', label: 'Marketplace', section: 'Discover', icon: <ShoppingBagRegular /> },
  { path: '/bookings', label: 'My Bookings', section: 'My Living', icon: <CalendarRegular /> },
  { path: '/saved', label: 'Saved Listings', section: 'My Living', icon: <BookmarkRegular /> },
  { path: '/payments', label: 'Payments', section: 'My Living', icon: <WalletCreditCardRegular /> },
  { path: '/owner', label: 'Owner Dashboard', section: 'Workspace', icon: <BuildingRegular /> },
  { path: '/admin', label: 'Admin Console', section: 'Workspace', icon: <BuildingRegular /> },
  { path: '/profile', label: 'Profile', section: 'Account', icon: <PeopleRegular /> },
  { path: '/settings', label: 'Settings', section: 'Account', icon: <SettingsRegular /> },
  { path: '/messages', label: 'Messages', section: 'Account', icon: <MailRegular /> },
  { path: '/ai', label: 'AI Assistant', section: 'Account', icon: <ChatRegular /> },
]

const MEAL_STOCK_IMAGES: Record<string, string> = {
  breakfast: 'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?w=900',
  lunch: 'https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=900',
  dinner: 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=900',
}

function resolveMealImage(meal: Meal): string {
  const title = (meal.name ?? meal.meal ?? '').toLowerCase()
  const isDefaultGeneric =
    !meal.image ||
    meal.image === 'https://images.unsplash.com/photo-1547592180-85f173990554?w=900' ||
    meal.image.includes('photo-1547592180')
  if (isDefaultGeneric) {
    if (title.includes('breakfast')) return MEAL_STOCK_IMAGES.breakfast
    if (title.includes('lunch')) return MEAL_STOCK_IMAGES.lunch
    if (title.includes('dinner')) return MEAL_STOCK_IMAGES.dinner
  }
  return resolveImageUrl(meal.image, FALLBACK_MEAL_IMAGE)
}

function usePath(): [string, (path: string) => void] {
  const [path, setPath] = useState(window.location.pathname)
  const navigate = useCallback((next: string) => {
    window.history.pushState({}, '', next)
    setPath(next)
    window.scrollTo({ top: 0, behavior: 'auto' })
  }, [])
  useEffect(() => {
    const pop = () => setPath(window.location.pathname)
    window.addEventListener('popstate', pop)
    return () => window.removeEventListener('popstate', pop)
  }, [])
  return [path, navigate]
}

function LoadingGrid() {
  return (
    <div className="content-grid">
      {[1, 2, 3].map((item) => (
        <Card key={item}>
          <Skeleton>
            <SkeletonItem size={128} />
            <SkeletonItem />
            <SkeletonItem />
          </Skeleton>
        </Card>
      ))}
    </div>
  )
}

function EmptyState({ title, action, onAction }: { title: string; action: string; onAction?: () => void }) {
  return (
    <Card className="empty-state">
      <SearchRegular />
      <h3>{title}</h3>
      <p>Try another filter or check back soon.</p>
      <Button appearance="primary" onClick={onAction}>
        {action}
      </Button>
    </Card>
  )
}

function ErrorState({ retry }: { retry: () => void }) {
  return (
    <MessageBar intent="error">
      <MessageBarBody>Student services are temporarily unavailable.</MessageBarBody>
      <Button appearance="secondary" onClick={retry}>
        Retry
      </Button>
    </MessageBar>
  )
}

function App() {
  return (
    <LocationProvider>
      <AppShell />
    </LocationProvider>
  )
}

function AppShell() {
  const [path, navigate] = usePath()
  const [user, setUser] = useState<User | null>(null)
  const [authView, setAuthView] = useState<'app' | 'login' | 'create'>('app')
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [notifOpen, setNotifOpen] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [selectedMealForBooking, setSelectedMealForBooking] = useState<Meal | null>(null)
  const { location, openModal } = useLocationContext()

  const refreshNotifications = useCallback(() => {
    void api
      .listNotifications()
      .then((res) => {
        setNotifications(res.notifications)
        setUnreadCount(res.unreadCount)
      })
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    api
      .getCurrentUser()
      .then((next) => {
        setUser(next)
        if (next.role === 'admin' && window.location.pathname === '/') navigate('/admin')
        else if (next.role !== 'student' && window.location.pathname === '/') navigate('/owner')
        refreshNotifications()
      })
      .catch(() => setAuthView('login'))
  }, [navigate, refreshNotifications])

  useEffect(() => {
    if (path === '/ai') window.setTimeout(() => window.dispatchEvent(new CustomEvent('studenthub-ai-open')), 100)
    if (user) refreshNotifications()
  }, [path, user, refreshNotifications])

  if (authView === 'login') {
    return (
      <LoginView
        onLogin={async (email, password) => {
          const next = await api.login({ email, password })
          setUser(next)
          setAuthView('app')
          if (next.role === 'admin') navigate('/admin')
          else if (next.role !== 'student') navigate('/owner')
          else navigate('/')
          window.dispatchEvent(new CustomEvent('studenthub-thank', { detail: `Welcome back, ${next.name}.` }))
        }}
        onCreate={() => setAuthView('create')}
      />
    )
  }

  if (authView === 'create') {
    return (
      <CreateAccountView
        onCreated={async (created) => {
          setUser(created)
          setAuthView('app')
          if (created.role !== 'student') navigate('/owner')
          else navigate('/')
          window.dispatchEvent(new CustomEvent('studenthub-thank', { detail: `Thank you, ${created.name}. Your account is ready!` }))
        }}
        onCancel={() => setAuthView('login')}
      />
    )
  }

  const visibleRoutes = routes.filter((route) => {
    if (route.path === '/owner') return user && user.role !== 'student'
    if (route.path === '/admin') return user?.role === 'admin'
    return true
  })
  const sidebarSections = ['Discover', 'My Living', 'Workspace', 'Account']
    .map((section) => ({
      section,
      items: visibleRoutes.filter((route) => route.section === section),
    }))
    .filter((group) => group.items.length > 0)

  const handleNavigate = (targetPath: string) => {
    navigate(targetPath)
    setMobileNavOpen(false)
    setNotifOpen(false)
  }

  const handleBookMealFromDashboard = (meal: Meal) => {
    setSelectedMealForBooking(meal)
    handleNavigate('/mess')
  }

  return (
    <div className="app-shell">
      <AppHeader
        path={path}
        user={user}
        notifications={notifications}
        unreadCount={unreadCount}
        notifOpen={notifOpen}
        mobileNavOpen={mobileNavOpen}
        onToggleMobileNav={() => setMobileNavOpen((open) => !open)}
        onNavigate={handleNavigate}
        onToggleNotif={() => {
          setNotifOpen((o) => !o)
          refreshNotifications()
        }}
        onMarkAllRead={() => void api.markAllNotificationsRead().then(refreshNotifications)}
        onMarkRead={(id, link) => {
          void api.markNotificationRead(id).then(refreshNotifications)
          if (link) handleNavigate(link)
          setNotifOpen(false)
        }}
        onSignOut={async () => {
          await api.logout()
          setUser(null)
          setAuthView('login')
        }}
      />

      <LocationModal />
      <ThankYouToast />

      <div className="app-body">
        {mobileNavOpen && <div className="sidebar-backdrop" onClick={() => setMobileNavOpen(false)} aria-hidden="true" />}
        <aside className={`sidebar ${mobileNavOpen ? 'sidebar--open' : ''}`} aria-label="Main navigation">
          <div className="sidebar-drawer-header">
            <span>Navigation</span>
            <Button appearance="subtle" icon={<DismissRegular />} aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />
          </div>

          <button type="button" className="sidebar-location-card" onClick={() => { setMobileNavOpen(false); openModal() }}>
            <span className="sidebar-location-card__icon">
              <LocationRegular />
            </span>
            <span className="sidebar-location-card__copy">
              <small>Deliver to</small>
              <strong>{location.label}</strong>
            </span>
            <span className="sidebar-location-card__cta">Change</span>
          </button>

          <nav className="sidebar-nav">
            {sidebarSections.map((group) => (
              <div className="sidebar-section" key={group.section}>
                <div className="sidebar-label">{group.section}</div>
                <div className="sidebar-items">
                  {group.items.map((route) => {
                    const active = path === route.path
                    return (
                      <button
                        type="button"
                        key={route.path}
                        className={`sidebar-item ${active ? 'sidebar-item--active' : ''}`}
                        aria-current={active ? 'page' : undefined}
                        onClick={() => handleNavigate(route.path)}
                      >
                        <span className="sidebar-item__icon">{route.icon}</span>
                        <span>{route.label}</span>
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
          </nav>
        </aside>

        <main className="main-content">
          {path === '/' && (
            <>
              <LiveCampusWidget />
              <StudentFeatureMarquee />
              <Dashboard
                navigate={handleNavigate}
                user={user}
                notifications={notifications}
                unreadCount={unreadCount}
                onBookMeal={handleBookMealFromDashboard}
              />
            </>
          )}
          {path === '/hostels' && <RoomsView user={user} />}
          {path === '/roommates' && <RoommatesPage />}
          {path === '/mess' && (
            <MessPage
              user={user}
              preselectedMeal={selectedMealForBooking}
              onClearPreselected={() => setSelectedMealForBooking(null)}
            />
          )}
          {path === '/marketplace' && <MarketplaceView user={user} />}
          {path === '/bookings' && <BookingsPage user={user} navigate={handleNavigate} />}
          {path === '/saved' && <SavedListingsPage navigate={handleNavigate} />}
          {path === '/payments' && <PaymentsPage navigate={handleNavigate} />}
          {path === '/owner' && <OwnerDashboard user={user} navigate={handleNavigate} />}
          {path === '/admin' && <AdminDashboard user={user} />}
          {path === '/profile' && <ProfilePage user={user} onUpdated={setUser} />}
          {path === '/settings' && <UtilityPage key="settings" title="Settings" eyebrow="Location, campus & notification preferences" navigate={handleNavigate} />}
          {path === '/ai' && <UtilityPage key="ai" title="StudentHub AI" eyebrow="Ask, compare and decide" navigate={handleNavigate} />}
          {path === '/messages' && <MessagesPage />}
        </main>
      </div>

      <StudentSafetyFooter navigate={handleNavigate} />
      <AIChatWidget onNavigate={handleNavigate} />
    </div>
  )
}

function StudentFeatureMarquee() {
  const highlights = [
    'Verified student accommodation',
    'Zero brokerage fees',
    'Fresh daily mess plans',
    'Direct owner & seller orders',
    'Real-time booking & payment tracking',
  ]
  return (
    <section className="student-marquee" aria-label="StudentHub platform standards">
      <div className="student-marquee__track">
        {highlights.map((feature, index) => (
          <span key={feature}>
            <b>0{index + 1}</b>
            {feature}
          </span>
        ))}
      </div>
    </section>
  )
}

function HowItWorks() {
  const steps = [
    { number: '01', title: 'Set Location & Discover', text: 'Pick your city, area, or campus and explore verified rooms, mess menus, and essentials.' },
    { number: '02', title: 'Compare Options', text: 'Review monthly rents, meal timings, roommate compatibility, and facilities side by side.' },
    { number: '03', title: 'Book & Checkout', text: 'Check real-time room availability, book mess plans, and pay securely with Razorpay or UPI.' },
    { number: '04', title: 'Track Live', text: 'Follow booking approvals, meal renewals, and marketplace deliveries from one dashboard.' },
  ]
  return (
    <section className="how-it-works">
      <div className="how-it-works__heading">
        <span className="eyebrow">How StudentHub works</span>
        <h2>From search to a student-ready plan</h2>
        <p>Four clear steps for finding, comparing, booking, and paying for student services.</p>
      </div>
      <div className="how-it-works__grid">
        {steps.map((step) => (
          <article key={step.number}>
            <span>{step.number}</span>
            <h3>{step.title}</h3>
            <p>{step.text}</p>
          </article>
        ))}
      </div>
    </section>
  )
}

function UtilityPage({ title, eyebrow, navigate }: { title: string; eyebrow: string; navigate: (path: string) => void }) {
  const isAI = title === 'StudentHub AI'
  const { location, openModal, selectLocation } = useLocationContext()
  const [selectedCampus, setSelectedCampus] = useState(location.label)
  const [locationError, setLocationError] = useState('')

  useEffect(() => {
    setSelectedCampus(location.label)
  }, [location.label])

  return (
    <>
      <PageHeader title={title} eyebrow={eyebrow} />
      <div className="utility-grid">
        <Card className="utility-feature">
          {isAI ? (
            <>
              <h2>AI campus assistant</h2>
              <p>The assistant compares rooms, roommate profiles, mess options and marketplace products using live StudentHub data.</p>
              <Button
                appearance="primary"
                onClick={() =>
                  window.dispatchEvent(new CustomEvent('studenthub-ai-open', { detail: 'Help me plan an affordable student living setup' }))
                }
              >
                Open assistant
              </Button>
            </>
          ) : (
            <>
              <h2>Location &amp; campus preferences</h2>
              <p>Your active location stays synced across the navigation bar, room discovery, and delivery forms.</p>
              <div className="settings-location-preview">
                <div>
                  <small>Active Location</small>
                  <strong>{location.label}</strong>
                  <span>{location.subtitle}</span>
                </div>
                <Button appearance="secondary" icon={<LocationRegular />} onClick={openModal}>
                  Open Location Picker
                </Button>
              </div>
              <Field
                label="Quick update city, area, or campus"
                validationState={locationError ? 'error' : 'none'}
                validationMessage={locationError || undefined}
              >
                <Input
                  value={selectedCampus}
                  onChange={(_, d) => {
                    setSelectedCampus(d.value)
                    if (locationError) setLocationError('')
                  }}
                />
              </Field>
              <div className="header-actions-row">
                <Button
                  appearance="primary"
                  onClick={() => {
                    const res = selectLocation({ label: selectedCampus, subtitle: 'Saved from Settings', source: 'search' }, { saveAddress: true })
                    if (!res.ok) setLocationError(res.error ?? 'Please enter a valid location.')
                  }}
                >
                  Save preference
                </Button>
                <Button appearance="secondary" onClick={() => navigate('/')}>
                  Return to dashboard
                </Button>
              </div>
            </>
          )}
        </Card>
      </div>
    </>
  )
}

function PageHeader({ title, eyebrow, action, onAction }: { title: string; eyebrow?: string; action?: string; onAction?: () => void }) {
  return (
    <div className="page-header">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
      </div>
      {action && (
        <Button appearance="primary" icon={<SearchRegular />} onClick={onAction}>
          {action}
        </Button>
      )}
    </div>
  )
}

function Dashboard({
  navigate,
  user,
  notifications,
  unreadCount,
  onBookMeal,
}: {
  navigate: (path: string) => void
  user: User | null
  notifications: NotificationItem[]
  unreadCount: number
  onBookMeal: (meal: Meal) => void
}) {
  const [now, setNow] = useState(() => new Date())
  const [hostels, setHostels] = useState<Hostel[]>([])
  const [roommates, setRoommates] = useState<Roommate[]>([])
  const [meals, setMeals] = useState<Meal[]>([])
  const [listings, setListings] = useState<Listing[]>([])
  const [combinations, setCombinations] = useState<LivingCombination[]>([])
  const [comboAlternatives, setComboAlternatives] = useState<LivingCombination[]>([])
  const [comboExplanation, setComboExplanation] = useState('')
  const [comboLocation, setComboLocation] = useState('')
  const [comboPriority, setComboPriority] = useState('balanced')
  const [comboDiet, setComboDiet] = useState('')
  const [comboHobbies, setComboHobbies] = useState('')
  const [payments, setPayments] = useState<PaymentRecord[]>([])
  const [bookings, setBookings] = useState<RoomBooking[]>([])
  const [orders, setOrders] = useState<ProductOrder[]>([])
  const [monthlyBudget, setMonthlyBudget] = useState('15000')
  const [error, setError] = useState(false)
  const { location, openModal } = useLocationContext()
  const heroRef = useRef<HTMLElement | null>(null)
  const [heroRevealed, setHeroRevealed] = useState(() => {
    if (typeof window === 'undefined') return true
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return true
    return typeof IntersectionObserver === 'undefined'
  })

  useEffect(() => {
    if (heroRevealed) return
    const node = heroRef.current
    if (!node) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setHeroRevealed(true)
          observer.disconnect()
        }
      },
      { threshold: 0.12, rootMargin: '0px 0px -24px 0px' },
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [heroRevealed])

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  const load = useCallback(() => {
    setError(false)
    const demoBookings: RoomBooking[] = JSON.parse(localStorage.getItem('studenthub.demoBookings') ?? '[]')
    void Promise.allSettled([
      api.listHostels(),
      api.listRoommates(),
      api.getMessMenu(),
      api.listProducts(),
      api.getCombinations({
        maxMonthlyCost: monthlyBudget ? Number(monthlyBudget) : undefined,
        location: comboLocation.trim() || undefined,
        priority: comboPriority !== 'balanced' ? comboPriority : undefined,
        diet: comboDiet || undefined,
        hobbies: comboHobbies.trim() || undefined,
      }),
      api.listPayments(),
      api.listMyRoomBookings(),
      api.listOrders(),
    ]).then((results) => {
      const [hostelResult, roommateResult, mealResult, listingResult, combinationResult, paymentResult, bookingResult, orderResult] = results
      if (hostelResult.status === 'fulfilled') setHostels(hostelResult.value)
      if (roommateResult.status === 'fulfilled') setRoommates(roommateResult.value)
      if (mealResult.status === 'fulfilled') setMeals(mealResult.value)
      if (listingResult.status === 'fulfilled') setListings(listingResult.value)
      if (combinationResult.status === 'fulfilled') {
        setCombinations(combinationResult.value.combinations)
        setComboAlternatives(combinationResult.value.alternatives ?? [])
        setComboExplanation(combinationResult.value.explanation ?? '')
      }
      if (paymentResult.status === 'fulfilled') setPayments(paymentResult.value)
      if (bookingResult.status === 'fulfilled') setBookings([...demoBookings, ...bookingResult.value])
      else setBookings(demoBookings)
      if (orderResult.status === 'fulfilled') setOrders(orderResult.value)
      if (results.slice(0, 5).every((result) => result.status === 'rejected')) setError(true)
    })
  }, [monthlyBudget, comboLocation, comboPriority, comboDiet, comboHobbies])

  useEffect(() => {
    load()
  }, [load])

  const firstName = user?.name?.split(' ')[0] ?? 'Student'
  const greeting = getGreeting(now)
  const formattedDate = formatLocalDate(now)
  const formattedTime = formatLocalTime(now, false)

  const totalPaid = payments
    .filter((p) => p.status === 'paid' || p.status === 'completed')
    .reduce((sum, p) => sum + p.amount, 0)
  const pendingPaymentsCount = payments.filter((p) => p.status === 'pending' || p.status === 'created').length
  const parsedBudget = Number(monthlyBudget) || 15000
  const remainingBudget = Math.max(0, parsedBudget - totalPaid)

  if (error) {
    return (
      <>
        <PageHeader title={`${greeting}, ${firstName}`} />
        <ErrorState retry={load} />
      </>
    )
  }

  return (
    <>
      {/* Hero Banner */}
      <section
        ref={heroRef}
        className={`dashboard-hero dashboard-hero--scroll-reveal ${heroRevealed ? 'is-revealed' : ''}`}
      >
        <div className="dashboard-hero__content">
          <div className="dashboard-hero__meta hero-reveal-item hero-reveal-item--1">
            <span className="eyebrow dashboard-hero__eyebrow">StudentHub Living &amp; Dining</span>
            <span className="dashboard-hero__datetime">
              <CalendarRegular /> {formattedDate} · {formattedTime}
            </span>
          </div>
          <h1 className="hero-reveal-item hero-reveal-item--2">
            <span className="hero-highlight">{greeting}</span>, {firstName}
          </h1>
          <p className="hero-reveal-item hero-reveal-item--3">
            Verified rooms, fresh daily mess menus, compatible roommates, and campus essentials around{' '}
            <strong>{location.label}</strong> — with zero brokerage.
          </p>

          <div className="dashboard-hero__toolbar hero-reveal-item hero-reveal-item--4">
            <button type="button" className="hero-location-pill" onClick={openModal}>
              <span className="hero-location-pill__icon">
                <LocationRegular />
              </span>
              <span>
                <small>Deliver to</small>
                <strong>{location.label}</strong>
              </span>
              <span className="hero-location-pill__change">Change Location</span>
            </button>

            <div className="dashboard-hero__actions">
              <Button appearance="primary" size="large" icon={<FoodRegular />} onClick={() => navigate('/mess')}>
                Explore Mess Menu
              </Button>
              <Button appearance="secondary" size="large" icon={<BuildingRegular />} onClick={() => navigate('/hostels')}>
                Find Rooms
              </Button>
            </div>
          </div>

          <div className="dashboard-hero__trust hero-reveal-item hero-reveal-item--5">
            <span><strong>{hostels.filter((item) => item.verified).length}</strong> verified stays</span>
            <span><strong>{meals.length}</strong> daily meals</span>
            <span><strong>{listings.filter((item) => item.inStock).length}</strong> essentials in stock</span>
          </div>
        </div>

        <div className="dashboard-hero__visual hero-reveal-item hero-reveal-item--6">
          <img
            className="dashboard-hero__photo"
            src="https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?w=1000"
            onError={handleImageError(FALLBACK_ROOM_IMAGE)}
            alt="Student accommodation and study-friendly living space"
          />
          <div className="dashboard-hero__visual-badge">
            <Badge appearance="tint" color="success">Active Campus Hub</Badge>
            <strong>{location.label}</strong>
          </div>
        </div>
      </section>

      {/* Quick Actions Strip */}
      <section className="quick-actions-strip" aria-label="Quick actions">
        <button type="button" className="quick-action-tile" onClick={() => navigate('/mess')}>
          <span className="quick-action-tile__icon"><FoodRegular /></span>
          <div><strong>Today&apos;s Mess</strong><small>Breakfast, lunch &amp; dinner</small></div>
        </button>
        <button type="button" className="quick-action-tile" onClick={() => navigate('/hostels')}>
          <span className="quick-action-tile__icon"><BuildingRegular /></span>
          <div><strong>Find Rooms</strong><small>{hostels.length} verified stays</small></div>
        </button>
        <button type="button" className="quick-action-tile" onClick={() => navigate('/roommates')}>
          <span className="quick-action-tile__icon"><PeopleRegular /></span>
          <div><strong>Roommates</strong><small>{roommates.length} compatible matches</small></div>
        </button>
        <button type="button" className="quick-action-tile" onClick={() => navigate('/marketplace')}>
          <span className="quick-action-tile__icon"><ShoppingBagRegular /></span>
          <div><strong>Marketplace</strong><small>Books &amp; essentials</small></div>
        </button>
        <button type="button" className="quick-action-tile" onClick={() => navigate('/bookings')}>
          <span className="quick-action-tile__icon"><CalendarRegular /></span>
          <div><strong>My Bookings</strong><small>{bookings.length} room records</small></div>
        </button>
        <button type="button" className="quick-action-tile" onClick={() => navigate('/payments')}>
          <span className="quick-action-tile__icon"><WalletCreditCardRegular /></span>
          <div><strong>Payments</strong><small>{payments.length} transactions</small></div>
        </button>
      </section>

      {/* Today's Meal Menu (Breakfast, Lunch, Dinner Food Cards) */}
      <section className="dashboard-meals-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Fresh campus dining</span>
            <h2>Today&apos;s Meal Menu</h2>
          </div>
          <Button appearance="secondary" onClick={() => navigate('/mess')}>
            View Full Mess Menu
          </Button>
        </div>
        {meals.length === 0 ? (
          <Card className="empty-state">
            <FoodRegular />
            <h3>No meals published yet</h3>
            <p>Check the Mess Dining page to refresh or subscribe to a monthly plan.</p>
            <Button appearance="primary" onClick={() => navigate('/mess')}>Open Mess Menu</Button>
          </Card>
        ) : (
          <div className="food-cards-grid">
            {meals.slice(0, 6).map((meal) => {
              const mealTitle = meal.name ?? meal.meal ?? 'Campus Meal'
              const statusColor = meal.state === 'Serving' ? 'success' : meal.state === 'Upcoming' ? 'warning' : 'informative'
              return (
                <Card key={meal.id} className="food-card">
                  <div className="food-card__media">
                    <img
                      src={resolveMealImage(meal)}
                      onError={handleImageError(FALLBACK_MEAL_IMAGE)}
                      alt={mealTitle}
                    />
                    <div className="food-card__badges">
                      <Badge appearance="filled" color={statusColor}>
                        {meal.state}
                      </Badge>
                      <span className="food-card__rating">
                        <StarFilled /> {(meal.rating ?? 4.6).toFixed(1)}
                      </span>
                    </div>
                  </div>
                  <div className="food-card__body">
                    <div className="food-card__time">
                      <ClockRegular /> <span>{meal.time}</span>
                    </div>
                    <h3>{mealTitle}</h3>
                    <p>{meal.menu}</p>
                  </div>
                  <div className="food-card__footer">
                    <div className="food-card__price">
                      <strong>₹{(meal.price ?? 80).toLocaleString('en-IN')}</strong>
                      <small>per meal</small>
                    </div>
                    <Button appearance="primary" onClick={() => onBookMeal(meal)}>
                      Book Now
                    </Button>
                  </div>
                </Card>
              )
            })}
          </div>
        )}
      </section>

      {/* Wallet Balance, Booking History, Notifications & Profile Overview */}
      <section className="dashboard-bento-grid">
        <Card className="bento-card bento-card--wallet">
          <div className="bento-card__head">
            <div>
              <span className="eyebrow">Campus Wallet &amp; Budget</span>
              <h3>₹{remainingBudget.toLocaleString('en-IN')}</h3>
            </div>
            <span className="bento-card__icon">
              <WalletCreditCardRegular />
            </span>
          </div>
          <p className="bento-card__sub">
            Remaining of your ₹{parsedBudget.toLocaleString('en-IN')} monthly living budget
          </p>
          <div className="wallet-stats-row">
            <div>
              <span>Verified Paid</span>
              <strong>₹{totalPaid.toLocaleString('en-IN')}</strong>
            </div>
            <div>
              <span>Pending</span>
              <strong>{pendingPaymentsCount}</strong>
            </div>
            <div>
              <span>Records</span>
              <strong>{payments.length}</strong>
            </div>
          </div>
          <div className="bento-card__actions">
            <Button appearance="primary" onClick={() => navigate('/payments')}>Manage Payments</Button>
            <Button appearance="subtle" onClick={() => navigate('/mess')}>Renew Mess</Button>
          </div>
        </Card>

        <Card className="bento-card">
          <div className="bento-card__head">
            <div>
              <span className="eyebrow">Recent Activity</span>
              <h3>Booking &amp; Order History</h3>
            </div>
            <Button size="small" appearance="subtle" onClick={() => navigate('/bookings')}>
              View all
            </Button>
          </div>
          {bookings.length === 0 && orders.length === 0 ? (
            <p className="bento-empty">No room bookings or marketplace orders yet. Explore rooms or essentials to start.</p>
          ) : (
            <div className="bento-list">
              {bookings.slice(0, 2).map((b) => (
                <div key={b.id} className="bento-list-row">
                  <div>
                    <strong>{b.hostelName}</strong>
                    <small>{b.bookingCode} · {b.checkInDate}</small>
                  </div>
                  <div className="bento-list-row__right">
                    <b>₹{b.totalAmount.toLocaleString('en-IN')}</b>
                    <Badge appearance="tint" color={b.status === 'Paid' ? 'success' : b.status === 'Cancelled' ? 'danger' : 'warning'}>
                      {b.status}
                    </Badge>
                  </div>
                </div>
              ))}
              {orders.slice(0, 2).map((o) => (
                <div key={o.id} className="bento-list-row">
                  <div>
                    <strong>Order {o.orderNumber}</strong>
                    <small>{o.items.length} item(s) · {o.deliveryAddress}</small>
                  </div>
                  <div className="bento-list-row__right">
                    <b>₹{o.totalAmount.toLocaleString('en-IN')}</b>
                    <Badge appearance="tint" color={o.paymentStatus === 'paid' ? 'success' : 'warning'}>
                      {o.status}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="bento-card">
          <div className="bento-card__head">
            <div>
              <span className="eyebrow">Account &amp; Alerts</span>
              <h3>Profile &amp; Notifications</h3>
            </div>
            <Badge appearance="tint" color={unreadCount > 0 ? 'warning' : 'success'}>
              {unreadCount} unread
            </Badge>
          </div>
          <div className="dashboard-profile-mini">
            <Avatar name={user?.name ?? 'Student'} size={48} />
            <div>
              <strong>{user?.name ?? 'Student'}</strong>
              <span>{user?.email}</span>
              <small>{location.label} · {user?.course || user?.role || 'student'}</small>
            </div>
          </div>
          <div className="bento-list">
            {notifications.length === 0 ? (
              <p className="bento-empty">You are all caught up on alerts.</p>
            ) : (
              notifications.slice(0, 2).map((n) => (
                <div key={n.id} className="bento-list-row">
                  <div>
                    <strong>{n.title}</strong>
                    <small>{n.message}</small>
                  </div>
                  <AlertRegular />
                </div>
              ))
            )}
          </div>
          <div className="bento-card__actions">
            <Button appearance="secondary" onClick={() => navigate('/profile')}>Edit Profile</Button>
            <Button appearance="subtle" onClick={() => navigate('/messages')}>Messages</Button>
          </div>
        </Card>
      </section>

      {/* KPI Metrics */}
      <section className="kpi-grid">
        <Card className="kpi">
          <div className="kpi-label"><span>Available rooms</span><BuildingRegular /></div>
          <strong>{hostels.length} hostels listed</strong>
          <Badge appearance="tint" color="success">{hostels.filter((item) => item.verified).length} verified</Badge>
        </Card>
        <Card className="kpi">
          <div className="kpi-label"><span>Mess services</span><FoodRegular /></div>
          <strong>{meals.length ? `${meals.length} meal options` : 'No menu loaded'}</strong>
          <span>{meals.find((item) => item.state === 'Serving')?.menu ?? "View today's menu"}</span>
        </Card>
        <Card className="kpi">
          <div className="kpi-label"><span>Roommate matches</span><PeopleRegular /></div>
          <strong>{roommates.length} compatible profiles</strong>
          <Badge appearance="tint" color="warning">{roommates.filter((item) => item.match >= 90).length} high confidence</Badge>
        </Card>
        <Card className="kpi">
          <div className="kpi-label"><span>Marketplace</span><BookmarkRegular /></div>
          <strong>{listings.length} active products</strong>
          <span>{listings.filter((item) => item.inStock).length} in stock right now</span>
        </Card>
      </section>

      {/* Decision Engine */}
      <section className="decision-engine">
        <div className="section-heading">
          <div><span className="eyebrow">Recommended StudentHub package</span><h2>Best complete living combination</h2></div>
          <div className="budget-picker">
            <Field label="Monthly budget (₹)">
              <Input type="number" value={monthlyBudget} onChange={(_, data) => setMonthlyBudget(data.value)} placeholder="15000" />
            </Field>
            <Field label="City / Area">
              <Input value={comboLocation} onChange={(_, data) => setComboLocation(data.value)} placeholder="All cities (e.g. Kanpur)" />
            </Field>
            <Field label="Priority">
              <select className="native-select" value={comboPriority} onChange={(e) => setComboPriority(e.target.value)}>
                <option value="balanced">Balanced (Default)</option>
                <option value="affordability">Cheapest / Affordability</option>
                <option value="safety">Safety First</option>
                <option value="location">Close to Campus</option>
                <option value="compatibility">Roommate Hobbies</option>
              </select>
            </Field>
            <Field label="Diet">
              <select className="native-select" value={comboDiet} onChange={(e) => setComboDiet(e.target.value)}>
                <option value="">Any diet</option>
                <option value="Vegetarian">Vegetarian</option>
                <option value="Non-Vegetarian">Non-Vegetarian</option>
              </select>
            </Field>
            <Field label="Hobbies">
              <Input value={comboHobbies} onChange={(_, data) => setComboHobbies(data.value)} placeholder="e.g. Cricket, Coding" />
            </Field>
            <Button appearance="primary" onClick={load}>Recalculate</Button>
          </div>
        </div>
        {combinations[0] ? (
          <Card className="decision-card">
            <div className="decision-card__main">
              <Badge appearance="tint" color="success">Decision score {combinations[0].decisionScore}/100</Badge>
              <h3>{combinations[0].room.name} + {combinations[0].roommate.name} + {combinations[0].mess.name}</h3>
              <p>
                {combinations[0].room.area}
                {combinations[0].room.distanceKm !== undefined ? ` (${combinations[0].room.distanceKm.toFixed(1)} km)` : ''}
                {' '}· Roommate match {combinations[0].roommate.match}% · Safety {combinations[0].safetyScore}/100
              </p>
              <div className="freshness-row">
                <Badge>{combinations[0].availability}</Badge>
                <Badge>{combinations[0].mess.dietType ?? 'Mess Plan'}</Badge>
                <Badge>{combinations[0].room.verified ? 'Verified housing' : 'Not verified'}</Badge>
                {combinations[0].remainingBudget !== null && combinations[0].remainingBudget !== undefined && (
                  <Badge appearance="tint" color={combinations[0].remainingBudget >= 0 ? 'success' : 'warning'}>
                    Remaining: ₹{combinations[0].remainingBudget.toLocaleString('en-IN')}
                  </Badge>
                )}
              </div>
              {combinations[0].whySelected && combinations[0].whySelected.length > 0 && (
                <ul className="ai-card__reasons">
                  {combinations[0].whySelected.map((reason, idx) => <li key={idx}>{reason}</li>)}
                </ul>
              )}
            </div>
            <div className="cost-breakdown">
              <strong>₹{combinations[0].monthlyCost.total.toLocaleString('en-IN')} / month</strong>
              {[
                ['Room', combinations[0].monthlyCost.room],
                ['Mess', combinations[0].monthlyCost.mess],
                ['Transport', combinations[0].monthlyCost.transport],
                ['Essentials', combinations[0].monthlyCost.essentials],
              ].map(([label, amount]) => (
                <div key={String(label)}>
                  <span>{label}</span>
                  <b>₹{Number(amount).toLocaleString('en-IN')}</b>
                </div>
              ))}
            </div>
          </Card>
        ) : (
          <Card className="decision-card">
            <div className="decision-card__main">
              <Badge appearance="tint" color="warning">No exact package within budget</Badge>
              <h3>No package fits ₹{monthlyBudget ? Number(monthlyBudget).toLocaleString('en-IN') : '0'} per month</h3>
              <p>{comboExplanation || 'Try increasing your monthly budget or clearing city/diet filters.'}</p>
              {comboAlternatives[0] && (
                <p>
                  Closest option: <strong>{comboAlternatives[0].room.name} + {comboAlternatives[0].mess.name}</strong> at{' '}
                  <strong>₹{comboAlternatives[0].monthlyCost.total.toLocaleString('en-IN')}/mo</strong>.
                </p>
              )}
            </div>
          </Card>
        )}
      </section>

      <section className="assistant-banner">
        <div>
          <span className="eyebrow">StudentHub AI</span>
          <h2>Find the right option at the lowest price</h2>
          <p>Compare rooms, roommates, mess plans, and essentials in one conversation.</p>
        </div>
        <div className="assistant-banner__actions">
          <Button appearance="primary" onClick={() => window.dispatchEvent(new CustomEvent('studenthub-ai-open', { detail: 'Find me the lowest price room with good safety and amenities' }))}>
            Ask for the best room
          </Button>
          <Button appearance="secondary" onClick={() => window.dispatchEvent(new CustomEvent('studenthub-ai-open', { detail: 'Find me a roommate matching my sleep, study, diet and hobbies' }))}>
            Find my roommate
          </Button>
        </div>
      </section>

      <HowItWorks />

      <section>
        <div className="section-heading"><h2>Explore StudentHub picks</h2><span>Updated just now</span></div>
        <div className="content-grid">
          {hostels.slice(0, 1).map((hostel) => (
            <Card key={hostel.id} className="spotlight-card">
              <div className="spotlight-card__media">
                <img
                  className="card-image"
                  src={resolveImageUrl(hostel.image, FALLBACK_ROOM_IMAGE)}
                  onError={handleImageError(FALLBACK_ROOM_IMAGE)}
                  alt={hostel.name}
                />
                <Badge appearance="filled" color={hostel.verified ? 'success' : 'warning'}>
                  {hostel.verified ? 'Verified Stay' : 'Listed'}
                </Badge>
              </div>
              <div className="card-copy">
                <h3>{hostel.name}</h3>
                <p>{hostel.area} · ₹{hostel.rent.toLocaleString('en-IN')}/mo</p>
              </div>
              <div className="spotlight-card__footer">
                <Button appearance="primary" onClick={() => navigate('/hostels')}>View &amp; book room</Button>
              </div>
            </Card>
          ))}
          {roommates.slice(0, 1).map((match) => (
            <Card key={match.id} className="spotlight-card">
              <div className="spotlight-card__head">
                <strong>Top roommate match</strong>
                <Badge appearance="tint" color="success">{match.match}% match</Badge>
              </div>
              <div className="person-row">
                <Avatar name={match.name} size={40} image={match.avatar ? { src: match.avatar } : undefined} />
                <div>
                  <strong>{match.name}</strong>
                  <p>{match.course} · {match.budget}</p>
                </div>
              </div>
              <div className="spotlight-card__footer">
                <Button appearance="primary" onClick={() => navigate('/roommates')}>Review match</Button>
              </div>
            </Card>
          ))}
          {listings.slice(0, 1).map((listing) => (
            <Card key={listing.id} className="spotlight-card">
              <div className="spotlight-card__media">
                <img
                  className="card-image"
                  src={resolveImageUrl(listing.image, FALLBACK_PRODUCT_IMAGE)}
                  onError={handleImageError(FALLBACK_PRODUCT_IMAGE)}
                  alt={listing.title}
                />
                <Badge appearance="filled" color="success">{listing.stock} in stock</Badge>
              </div>
              <div className="card-copy">
                <h3>{listing.title}</h3>
                <p>{listing.seller} · ₹{listing.price.toLocaleString('en-IN')}</p>
              </div>
              <div className="spotlight-card__footer">
                <Button appearance="secondary" onClick={() => navigate('/marketplace')}>Open marketplace</Button>
              </div>
            </Card>
          ))}
        </div>
      </section>

      <StudentDropdownTools navigate={navigate} />
      <FeatureStatus />
    </>
  )
}

function StudentDropdownTools({ navigate }: { navigate: (path: string) => void }) {
  const [expense, setExpense] = useState('')
  const [amount, setAmount] = useState('')
  const [people, setPeople] = useState('2')
  const [distance, setDistance] = useState('5')
  const [movingEstimate, setMovingEstimate] = useState<number | null>(null)
  const [verificationEmail, setVerificationEmail] = useState('')
  const [complaintTitle, setComplaintTitle] = useState('')
  const [complaintCategory, setComplaintCategory] = useState('Accommodation / Hostel')
  const [complaintProperty, setComplaintProperty] = useState('')
  const [complaintDate, setComplaintDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [complaintDescription, setComplaintDescription] = useState('')
  const [complaintError, setComplaintError] = useState('')
  const [complaintBusy, setComplaintBusy] = useState(false)
  const [selectedComplaint, setSelectedComplaint] = useState<ComplaintRecord | null>(null)
  const [payments, setPayments] = useState<{ id: string; purpose: string; amount: number; method: string; status: string }[]>([])
  const [complaints, setComplaints] = useState<ComplaintRecord[]>(() => loadLocalComplaints())

  const refreshComplaints = useCallback(async () => {
    const local = loadLocalComplaints()
    try {
      const serverRows = await api.listSupport()
      const merged = mergeComplaintRecords(serverRows, local)
      setComplaints(merged)
      saveLocalComplaints(merged)
    } catch {
      setComplaints(local)
    }
  }, [])

  useEffect(() => {
    api.listPayments().then(setPayments).catch(() => setPayments([]))
    void refreshComplaints()
  }, [refreshComplaints])

  const splitAmount = amount && people ? Number(amount) / Number(people) : 0

  const submitComplaint = async () => {
    const title = complaintTitle.trim()
    const desc = complaintDescription.trim()
    if (title.length < 2) {
      setComplaintError('Please enter a complaint title (at least 2 characters).')
      return
    }
    if (desc.length < 3) {
      setComplaintError('Please enter a detailed description of the issue (at least 3 characters).')
      return
    }
    if (complaintBusy) return
    setComplaintBusy(true)
    setComplaintError('')

    const complaintCode = generateComplaintCode()
    const related = complaintProperty.trim() || 'General StudentHub Service'
    const newRecord: ComplaintRecord = {
      id: `local-${complaintCode}`,
      complaintCode,
      title,
      category: complaintCategory,
      description: desc,
      relatedService: related,
      complaintDate: complaintDate || new Date().toISOString().slice(0, 10),
      status: 'Submitted',
    }

    try {
      await api.addSupport({
        subject: title,
        description: encodeComplaintPayload({
          complaintCode,
          category: complaintCategory,
          relatedService: related,
          complaintDate: newRecord.complaintDate,
          description: desc,
        }),
      })
      await refreshComplaints()
    } catch {
      const next = [newRecord, ...loadLocalComplaints()]
      saveLocalComplaints(next)
      setComplaints(next)
    } finally {
      setComplaintTitle('')
      setComplaintProperty('')
      setComplaintDescription('')
      setComplaintBusy(false)
      window.dispatchEvent(new CustomEvent('studenthub-thank', { detail: `Complaint ${complaintCode} submitted successfully.` }))
    }
  }

  const updateComplaintStatus = (record: ComplaintRecord, status: ComplaintStatus) => {
    saveStatusOverride(record.complaintCode, status)
    const updatedList = complaints.map((item) =>
      item.complaintCode === record.complaintCode ? { ...item, status } : item,
    )
    setComplaints(updatedList)
    saveLocalComplaints(updatedList)
    setSelectedComplaint({ ...record, status })
  }

  const verificationStatus = verificationEmail.toLowerCase().includes('.edu') || verificationEmail.toLowerCase().includes('.ac.') || verificationEmail.toLowerCase().includes('@college.')

  const statusColor = (status: ComplaintStatus) =>
    status === 'Resolved' ? 'success' : status === 'In Progress' || status === 'Under Review' ? 'warning' : 'informative'

  return (
    <section className="dropdown-tools">
      <div className="section-heading"><div><span className="eyebrow">Student tools</span><h2>Everything you need after choosing a stay</h2></div><span>Expandable assistant panels</span></div>

      {selectedComplaint && (
        <div className="complaint-modal-backdrop" role="dialog" aria-modal="true" aria-label="Complaint details" onClick={() => setSelectedComplaint(null)}>
          <Card className="complaint-modal" onClick={(e) => e.stopPropagation()}>
            <div className="detail-modal__header">
              <div>
                <div className="order-badges">
                  <Badge appearance="tint" color="informative">{selectedComplaint.complaintCode}</Badge>
                  <Badge appearance="tint" color={statusColor(selectedComplaint.status)}>{selectedComplaint.status}</Badge>
                </div>
                <h2>{selectedComplaint.title}</h2>
                <span className="eyebrow">{selectedComplaint.category} · Submitted on {selectedComplaint.complaintDate}</span>
              </div>
              <Button appearance="subtle" icon={<DismissRegular />} onClick={() => setSelectedComplaint(null)}>
                Close
              </Button>
            </div>
            <div className="detail-meta-list">
              <div><span>Complaint ID</span><strong>{selectedComplaint.complaintCode}</strong></div>
              <div><span>Category</span><strong>{selectedComplaint.category}</strong></div>
              <div><span>Related Property / Service</span><strong>{selectedComplaint.relatedService}</strong></div>
              <div><span>Date of Complaint</span><strong>{selectedComplaint.complaintDate}</strong></div>
            </div>
            <div className="complaint-modal__body">
              <h4>Issue Description</h4>
              <p>{selectedComplaint.description}</p>
            </div>
            <div className="complaint-modal__footer">
              <Field label="Status">
                <select
                  className="native-select"
                  value={selectedComplaint.status}
                  onChange={(e) => updateComplaintStatus(selectedComplaint, e.target.value as ComplaintStatus)}
                >
                  <option value="Submitted">Submitted</option>
                  <option value="Under Review">Under Review</option>
                  <option value="In Progress">In Progress</option>
                  <option value="Resolved">Resolved</option>
                </select>
              </Field>
              <Button appearance="primary" onClick={() => setSelectedComplaint(null)}>Done</Button>
            </div>
          </Card>
        </div>
      )}

      <div className="dropdown-tools__grid">
        <details className="tool-dropdown" open>
          <summary><span className="tool-dropdown__icon">LC</span><span><strong>Lifestyle compatibility</strong><small>Sleep, study, diet and habits</small></span></summary>
          <div className="tool-dropdown__body">
            <div className="compatibility-list"><div><span>Sleep schedule</span><b>Matched</b></div><div><span>Study style</span><b>Matched</b></div><div><span>Food preference</span><b>Review</b></div><div><span>Shared hobbies</span><b>Possible match</b></div></div>
            <Button appearance="primary" onClick={() => navigate('/roommates')}>Open roommate matching</Button>
          </div>
        </details>
        <details className="tool-dropdown">
          <summary><span className="tool-dropdown__icon">EN</span><span><strong>Emergency student network</strong><small>Campus and trusted personal contacts</small></span></summary>
          <div className="tool-dropdown__body">
            <div className="emergency-links"><a href="tel:112"><span>National emergency</span><strong>112</strong></a><a href="tel:1091"><span>Women helpline</span><strong>1091</strong></a><a href="tel:1098"><span>Child helpline</span><strong>1098</strong></a></div>
          </div>
        </details>
        <details className="tool-dropdown">
          <summary><span className="tool-dropdown__icon">SE</span><span><strong>Shared expenses</strong><small>Split rent and mess costs clearly</small></span></summary>
          <div className="tool-dropdown__body">
            <div className="split-expense-form">
              <Field label="Expense"><Input value={expense} onChange={(_, data) => setExpense(data.value)} placeholder="Rent or groceries" /></Field>
              <Field label="Amount"><Input type="number" value={amount} onChange={(_, data) => setAmount(data.value)} placeholder="2400" /></Field>
              <Field label="People"><Input type="number" value={people} onChange={(_, data) => setPeople(data.value)} /></Field>
            </div>
            {amount && people && <div className="expense-result"><span>Each person pays</span><strong>₹{splitAmount.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</strong></div>}
          </div>
        </details>
        <details className="tool-dropdown" open>
          <summary><span className="tool-dropdown__icon">CA</span><span><strong>Complaint assistant</strong><small>{complaints.length} recorded issue{complaints.length === 1 ? '' : 's'} · click to view details</small></span></summary>
          <div className="tool-dropdown__body">
            <div className="complaint-form-grid">
              <Field label="Complaint Title" required>
                <Input value={complaintTitle} onChange={(_, data) => setComplaintTitle(data.value)} placeholder="e.g., Water supply disruption" />
              </Field>
              <Field label="Category">
                <select className="native-select" value={complaintCategory} onChange={(e) => setComplaintCategory(e.target.value)}>
                  <option value="Accommodation / Hostel">Accommodation / Hostel</option>
                  <option value="Mess & Food">Mess &amp; Food</option>
                  <option value="Maintenance & Water">Maintenance &amp; Water</option>
                  <option value="Safety & Security">Safety &amp; Security</option>
                  <option value="Billing & Payment">Billing &amp; Payment</option>
                  <option value="Marketplace">Marketplace</option>
                  <option value="Other">Other</option>
                </select>
              </Field>
              <Field label="Related Property or Service">
                <Input value={complaintProperty} onChange={(_, data) => setComplaintProperty(data.value)} placeholder="e.g., The Scholar House" />
              </Field>
              <Field label="Date of Complaint">
                <Input type="date" value={complaintDate} onChange={(_, data) => setComplaintDate(data.value)} />
              </Field>
            </div>
            <Field label="Description of the Issue" required>
              <Textarea value={complaintDescription} onChange={(_, data) => setComplaintDescription(data.value)} placeholder="Describe the issue clearly including room number or service details..." />
            </Field>
            {complaintError && (
              <MessageBar intent="error"><MessageBarBody>{complaintError}</MessageBarBody></MessageBar>
            )}
            <Button appearance="primary" onClick={() => void submitComplaint()} disabled={complaintBusy}>
              {complaintBusy ? 'Submitting…' : 'Submit Complaint'}
            </Button>
            {complaints.length > 0 && (
              <div className="complaint-list">
                {complaints.map((item) => (
                  <div
                    className="support-request-row support-request-row--clickable"
                    key={item.complaintCode}
                    onClick={() => setSelectedComplaint(item)}
                  >
                    <div className="support-request-meta">
                      <strong>{item.title}</strong>
                      <small>{item.complaintCode} · {item.category} · {item.complaintDate}</small>
                    </div>
                    <div className="support-request-actions">
                      <Badge appearance="tint" color={statusColor(item.status)}>{item.status}</Badge>
                      <Button
                        size="small"
                        appearance="secondary"
                        onClick={(e) => {
                          e.stopPropagation()
                          setSelectedComplaint(item)
                        }}
                      >
                        View Details
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </details>
        <details className="tool-dropdown">
          <summary><span className="tool-dropdown__icon">SM</span><span><strong>Smart moving assistant</strong><small>Estimate a basic local move</small></span></summary>
          <div className="tool-dropdown__body">
            <Field label="Distance in km"><Input type="number" value={distance} onChange={(_, data) => setDistance(data.value)} /></Field>
            <Button appearance="primary" onClick={() => setMovingEstimate(Math.round(800 + Number(distance || 0) * 160))}>Calculate estimate</Button>
            {movingEstimate !== null && <div className="expense-result"><span>Estimated local moving cost</span><strong>₹{movingEstimate.toLocaleString('en-IN')}</strong></div>}
          </div>
        </details>
        <details className="tool-dropdown">
          <summary><span className="tool-dropdown__icon">CV</span><span><strong>College community check</strong><small>Format check only, not official verification</small></span></summary>
          <div className="tool-dropdown__body">
            <Field label="Institutional email"><Input type="email" value={verificationEmail} onChange={(_, data) => setVerificationEmail(data.value)} placeholder="name@college.edu" /></Field>
            {verificationEmail && <Badge appearance="tint" color={verificationStatus ? 'success' : 'warning'}>{verificationStatus ? 'Recognized format' : 'Format not recognized'}</Badge>}
          </div>
        </details>
        <details className="tool-dropdown">
          <summary><span className="tool-dropdown__icon">PY</span><span><strong>Payments &amp; bookings</strong><small>View transactions and reservations</small></span></summary>
          <div className="tool-dropdown__body">
            <div className="header-actions-row">
              <Button appearance="primary" onClick={() => navigate('/payments')}>View Payments</Button>
              <Button appearance="secondary" onClick={() => navigate('/bookings')}>My Bookings</Button>
            </div>
          </div>
        </details>
        <details className="tool-dropdown">
          <summary><span className="tool-dropdown__icon">HH</span><span><strong>Recent payment activity</strong><small>{payments.length} recorded transactions</small></span></summary>
          <div className="tool-dropdown__body">
            {payments.length ? (
              payments.slice(0, 5).map((payment) => (
                <div className="history-row" key={payment.id}>
                  <div><strong>{payment.purpose}</strong><span>{payment.method.toUpperCase()} · {payment.status}</span></div>
                  <b>₹{payment.amount.toLocaleString('en-IN')}</b>
                </div>
              ))
            ) : (
              <div className="tool-empty">No payment history yet.</div>
            )}
          </div>
        </details>
      </div>
    </section>
  )
}

function FeatureStatus() {
  const live = [
    ['Room discovery, availability & booking', 'Available'],
    ['Marketplace cart, stock & order flow', 'Available'],
    ['Seller & property owner dashboards', 'Available'],
    ['Razorpay order + signature verification', 'Gateway ready'],
    ['Real-time dashboard clock & greeting', 'Available'],
    ['Role-based auth & notifications', 'Available'],
  ]
  const gaps = [
    ['Real college database verification', 'Requires registrar or college identity API'],
    ['Live payment gateway capture', 'Requires RAZORPAY_KEY_ID & RAZORPAY_KEY_SECRET in .env'],
    ['Verified emergency provider network', 'Requires verified provider onboarding'],
  ]
  return (
    <section className="platform-status">
      <div className="section-heading"><h2>Platform capability status</h2><span>Running platform view</span></div>
      <div className="status-columns">
        <Card><h3>Available now</h3>{live.map(([name, state]) => <div className="status-row" key={name}><span>{name}</span><Badge appearance="tint" color="success">{state}</Badge></div>)}</Card>
        <Card><h3>Configuration / External APIs</h3>{gaps.map(([name, detail]) => <div className="status-row status-row--gap" key={name}><strong>{name}</strong><span>{detail}</span></div>)}</Card>
      </div>
    </section>
  )
}

function RoommatesPage() {
  const [matches, setMatches] = useState<Roommate[]>([])
  const [loading, setLoading] = useState(true)
  const [course, setCourse] = useState('')
  const [budgetMax, setBudgetMax] = useState('')
  const [preference, setPreference] = useState('')
  const [sleep, setSleep] = useState('')
  const [study, setStudy] = useState('')
  const [diet, setDiet] = useState('')
  const [hobby, setHobby] = useState('')

  const load = useCallback(
    (filters?: { course?: string; budgetMax?: number; preference?: string; sleep?: string; study?: string; diet?: string; hobby?: string }) => {
      void api.listRoommates(filters).then(setMatches).finally(() => setLoading(false))
    },
    [],
  )
  useEffect(() => {
    load()
  }, [load])
  const apply = () =>
    load({
      course: course.trim() || undefined,
      budgetMax: budgetMax ? Number(budgetMax) : undefined,
      preference: preference.trim() || undefined,
      sleep: sleep.trim() || undefined,
      study: study.trim() || undefined,
      diet: diet.trim() || undefined,
      hobby: hobby.trim() || undefined,
    })

  if (loading) return <><PageHeader title="Find Roommates" /><LoadingGrid /></>
  return (
    <>
      <PageHeader title="Find Roommates" eyebrow="Compatibility-ranked student matches" />
      <div className="roommates-layout">
        <Card className="roommates-filter-card">
          <div className="section-heading">
            <div>
              <h3>Roommate preferences</h3>
              <p className="eyebrow">Filter profiles by academic stream, budget, sleep habits, and lifestyle.</p>
            </div>
            <div className="form-actions">
              <Button appearance="primary" onClick={apply}>Find roommates</Button>
              <Button
                appearance="subtle"
                onClick={() => {
                  setCourse(''); setBudgetMax(''); setPreference(''); setSleep(''); setStudy(''); setDiet(''); setHobby('')
                  load()
                }}
              >
                Clear
              </Button>
            </div>
          </div>
          <div className="roommate-filter-grid">
            <Field label="Course"><Input value={course} onChange={(_, data) => setCourse(data.value)} placeholder="Computer Science" /></Field>
            <Field label="Maximum budget (₹/mo)"><Input type="number" value={budgetMax} onChange={(_, data) => setBudgetMax(data.value)} placeholder="9000" /></Field>
            <Field label="Lifestyle"><Input value={preference} onChange={(_, data) => setPreference(data.value)} placeholder="Clean, Quiet" /></Field>
            <Field label="Sleeping schedule"><Input value={sleep} onChange={(_, data) => setSleep(data.value)} placeholder="Early riser or night owl" /></Field>
            <Field label="Study style"><Input value={study} onChange={(_, data) => setStudy(data.value)} placeholder="Quiet study or group study" /></Field>
            <Field label="Diet"><Input value={diet} onChange={(_, data) => setDiet(data.value)} placeholder="Vegetarian" /></Field>
            <Field label="Hobbies"><Input value={hobby} onChange={(_, data) => setHobby(data.value)} placeholder="Chess, music, sports" /></Field>
          </div>
        </Card>
        {matches.length === 0 ? (
          <EmptyState title="No compatible matches yet" action="Reset filters" onAction={() => load()} />
        ) : (
          <section className="roommate-grid" aria-label="Compatible roommate profiles">
            {matches.map((match) => (
              <Card key={match.id} className="roommate-card">
                <div className="roommate-card__head">
                  <div className="person-row">
                    <Avatar name={match.name} size={40} image={match.avatar ? { src: match.avatar } : undefined} />
                    <div>
                      <strong className="roommate-card__name">{match.name}</strong>
                      <div className="roommate-card__course">{match.course}</div>
                    </div>
                  </div>
                  <Badge appearance="tint" color={match.match >= 85 ? 'success' : 'warning'}>
                    {match.match}% match
                  </Badge>
                </div>
                <div className="roommate-card__budget">
                  <span>Monthly budget</span>
                  <strong>{match.budget}</strong>
                </div>
                <div className="property-card__amenities">
                  {(match.preferences && match.preferences.length > 0 ? match.preferences : ['Open to preferences']).map((pref) => (
                    <span className="amenity-chip" key={`${match.id}-${pref}`}>{pref}</span>
                  ))}
                  {(match.hobbies ?? []).map((h) => (
                    <span className="amenity-chip" key={`${match.id}-hobby-${h}`}>{h}</span>
                  ))}
                </div>
                {match.explanation && <p className="ai-card__sub">{match.explanation}</p>}
                <div className="roommate-card__footer">
                  <Button
                    appearance="primary"
                    onClick={() => window.dispatchEvent(new CustomEvent('studenthub-thank', { detail: `Connection request sent to ${match.name}.` }))}
                  >
                    Connect
                  </Button>
                </div>
              </Card>
            ))}
          </section>
        )}
      </div>
    </>
  )
}

function MessPage({
  user,
  preselectedMeal,
  onClearPreselected,
}: {
  user: User | null
  preselectedMeal?: Meal | null
  onClearPreselected?: () => void
}) {
  const [meals, setMeals] = useState<Meal[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedMeal, setSelectedMeal] = useState<Meal | null>(preselectedMeal ?? null)
  const [planChoice, setPlanChoice] = useState<'monthly' | 'single'>(preselectedMeal ? 'single' : 'monthly')
  const [payMethod, setPayMethod] = useState<'razorpay' | 'upi'>('razorpay')
  const [paymentMessage, setPaymentMessage] = useState('')
  const [upiIntent, setUpiIntent] = useState('')
  const [upiQr, setUpiQr] = useState('')
  const [upiError, setUpiError] = useState('')
  const [showPlanForm, setShowPlanForm] = useState(false)
  const [plan, setPlan] = useState({ name: '', meal: '', menu: '', time: '', price: '', imageUrl: '' })
  const [planImage, setPlanImage] = useState<File | null>(null)
  const checkoutRef = useRef<HTMLDivElement | null>(null)
  const { location } = useLocationContext()

  const load = useCallback(() => {
    void api.getMessMenu().then(setMeals).finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (preselectedMeal) {
      setSelectedMeal(preselectedMeal)
      setPlanChoice('single')
      window.setTimeout(() => {
        checkoutRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
      }, 120)
    }
  }, [preselectedMeal])

  if (loading) return <><PageHeader title="Mess Menu & Dining" /><LoadingGrid /></>
  if (meals.length === 0) return <><PageHeader title="Mess Menu & Dining" /><EmptyState title="No menu published" action="Refresh" onAction={load} /></>

  const addPlan = async () => {
    try {
      let imageUrl = plan.imageUrl || undefined
      if (planImage) imageUrl = (await api.uploadImage(planImage)).objectUrl
      await api.createMessPlan({ name: plan.name, meal: plan.meal, menu: plan.menu, time: plan.time, price: Number(plan.price), imageUrl })
      setShowPlanForm(false)
      setPlan({ name: '', meal: '', menu: '', time: '', price: '', imageUrl: '' })
      setPlanImage(null)
      load()
      window.dispatchEvent(new CustomEvent('studenthub-thank', { detail: 'Your mess plan was published.' }))
    } catch (error) {
      window.dispatchEvent(new CustomEvent('studenthub-thank', { detail: error instanceof Error ? error.message : 'Mess plan could not be published.' }))
    }
  }

  const handleBookMealClick = (meal: Meal) => {
    setSelectedMeal(meal)
    setPlanChoice('single')
    setPaymentMessage('')
    setUpiError('')
    checkoutRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    window.dispatchEvent(
      new CustomEvent('studenthub-thank', {
        detail: `${meal.name ?? meal.meal ?? 'Meal'} selected. Complete checkout on the right.`,
      }),
    )
  }

  const checkoutTitle =
    planChoice === 'single' && selectedMeal
      ? `${selectedMeal.name ?? selectedMeal.meal} Meal Pass`
      : 'Monthly Mess Plan (22 meals)'
  const checkoutAmount =
    planChoice === 'single' && selectedMeal
      ? Number(selectedMeal.price ?? 90)
      : 2800

  const renew = async () => {
    setPaymentMessage('')
    setUpiError('')
    setUpiIntent('')
    setUpiQr('')
    try {
      if (payMethod === 'razorpay') {
        const payOrder = await api.createPaymentOrder({
          paymentType: 'mess',
          referenceId: Number(selectedMeal?.id) || 1,
        })
        const outcome = await runRazorpayFlow(payOrder, user, checkoutTitle)
        setPaymentMessage(outcome.message)
      } else {
        const result = await api.checkoutPayment({ purpose: checkoutTitle, amount: checkoutAmount, method: 'upi' })
        setUpiIntent(result.upiIntent ?? '')
        setUpiError(result.upiError ?? '')
        setUpiQr(result.upiQrData ? await QRCode.toDataURL(result.upiQrData, { width: 220, margin: 1 }) : '')
        setPaymentMessage(`UPI payment ${result.paymentId} is pending until gateway verification confirms it.`)
      }
    } catch (err) {
      setPaymentMessage(err instanceof Error ? err.message : 'Payment could not be initiated.')
    }
  }

  const canManage = user?.role === 'mess_owner' || user?.role === 'admin'
  return (
    <>
      <PageHeader
        title="Mess Menu & Dining"
        eyebrow={`Daily campus meals · Serving near ${location.label}`}
        {...(canManage ? { action: 'Add meal plan', onAction: () => setShowPlanForm(true) } : {})}
      />

      {showPlanForm && canManage && (
        <Card className="owner-publish-form">
          <h3>Publish a mess plan</h3>
          <div className="form-grid">
            <Field label="Mess name"><Input value={plan.name} onChange={(_, data) => setPlan({ ...plan, name: data.value })} /></Field>
            <Field label="Meal name"><Input value={plan.meal} onChange={(_, data) => setPlan({ ...plan, meal: data.value })} /></Field>
            <Field label="Menu"><Input value={plan.menu} onChange={(_, data) => setPlan({ ...plan, menu: data.value })} /></Field>
            <Field label="Serving time"><Input value={plan.time} onChange={(_, data) => setPlan({ ...plan, time: data.value })} /></Field>
            <Field label="Price"><Input type="number" value={plan.price} onChange={(_, data) => setPlan({ ...plan, price: data.value })} /></Field>
            <Field label="Meal image"><input className="native-file" type="file" accept="image/*" onChange={(event) => setPlanImage((event.target as HTMLInputElement).files?.[0] ?? null)} /></Field>
          </div>
          <div className="form-actions">
            <Button appearance="primary" onClick={addPlan} disabled={!plan.name || !plan.meal || !plan.menu || !plan.price}>Publish plan</Button>
            <Button appearance="subtle" onClick={() => setShowPlanForm(false)}>Cancel</Button>
          </div>
        </Card>
      )}

      <div className="mess-layout">
        <section className="food-cards-grid mess-cards-grid">
          {meals.map((meal) => {
            const mealTitle = meal.name ?? meal.meal ?? 'Mess Meal'
            const isSelected = selectedMeal?.id === meal.id && planChoice === 'single'
            const statusColor = meal.state === 'Serving' ? 'success' : meal.state === 'Upcoming' ? 'warning' : 'informative'
            return (
              <Card key={meal.id} className={`food-card ${isSelected ? 'food-card--selected' : ''}`}>
                <div className="food-card__media">
                  <img
                    src={resolveMealImage(meal)}
                    onError={handleImageError(FALLBACK_MEAL_IMAGE)}
                    alt={mealTitle}
                  />
                  <div className="food-card__badges">
                    <Badge appearance="filled" color={statusColor}>{meal.state}</Badge>
                    <span className="food-card__rating">
                      <StarFilled /> {(meal.rating ?? 4.5).toFixed(1)}
                    </span>
                  </div>
                </div>
                <div className="food-card__body">
                  <div className="food-card__time">
                    <ClockRegular /> <span>{meal.time}</span>
                  </div>
                  <h3>{mealTitle}</h3>
                  <p>{meal.menu}</p>
                </div>
                <div className="food-card__footer">
                  <div className="food-card__price">
                    <strong>₹{(meal.price ?? 80).toLocaleString('en-IN')}</strong>
                    <small>per plate</small>
                  </div>
                  <Button appearance="primary" onClick={() => handleBookMealClick(meal)}>
                    {isSelected ? 'Selected ✓' : 'Book Now'}
                  </Button>
                </div>
              </Card>
            )
          })}
        </section>

        <div ref={checkoutRef}>
          <Card className="mess-plan">
            <div className="mess-plan__header">
              <span className="eyebrow">Connected Dining Checkout</span>
              <h3>{checkoutTitle}</h3>
              <p>
                {planChoice === 'single' && selectedMeal
                  ? `${selectedMeal.menu} · ${selectedMeal.time}`
                  : 'Vegetarian & balanced · 22 meals · Flexible campus pickup'}
              </p>
            </div>

            <div className="mess-plan__mode-tabs">
              <button
                type="button"
                className={planChoice === 'monthly' ? 'is-active' : ''}
                onClick={() => {
                  setPlanChoice('monthly')
                  onClearPreselected?.()
                }}
              >
                Monthly Plan (₹2,800)
              </button>
              <button
                type="button"
                className={planChoice === 'single' ? 'is-active' : ''}
                disabled={!selectedMeal && meals.length === 0}
                onClick={() => {
                  if (!selectedMeal && meals[0]) setSelectedMeal(meals[0])
                  setPlanChoice('single')
                }}
              >
                Single Meal ({selectedMeal ? `₹${selectedMeal.price ?? 80}` : 'Select'})
              </button>
            </div>

            <div className="mess-plan__price-box">
              <span>Payable Total</span>
              <strong>₹{checkoutAmount.toLocaleString('en-IN')}</strong>
            </div>

            <Field label="Payment gateway">
              <select className="native-select" value={payMethod} onChange={(event) => setPayMethod(event.target.value as 'razorpay' | 'upi')}>
                <option value="razorpay">Razorpay Checkout</option>
                <option value="upi">Direct UPI QR</option>
              </select>
            </Field>
            <Button appearance="primary" size="large" disabled={user?.role !== 'student'} onClick={renew}>
              {user?.role === 'student' ? `Pay & Book ₹${checkoutAmount.toLocaleString('en-IN')}` : 'Students only'}
            </Button>
            {payMethod === 'upi' && upiIntent && (
              <div className="upi-actions">
                <Button appearance="primary" onClick={() => { window.location.href = upiIntent }}>Open UPI app</Button>
                {upiQr && <img className="upi-qr" src={upiQr} alt="UPI payment QR code" />}
                <span>Scan with Google Pay, PhonePe, Paytm or any UPI app.</span>
              </div>
            )}
            {payMethod === 'upi' && upiError && (
              <MessageBar intent="warning"><MessageBarBody>{upiError}. Set UPI_MERCHANT_VPA and restart the API.</MessageBarBody></MessageBar>
            )}
            {paymentMessage && (
              <MessageBar intent="info"><MessageBarBody>{paymentMessage}</MessageBarBody></MessageBar>
            )}
          </Card>
        </div>
      </div>
    </>
  )
}

function MessagesPage() {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<string>('c1')
  const [draft, setDraft] = useState('')
  const [sentByThread, setSentByThread] = useState<Record<string, string[]>>({})

  const load = useCallback(() => {
    void api.listConversations().then(setConversations).finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    load()
  }, [load])

  if (loading) return <><PageHeader title="Messages" /><LoadingGrid /></>
  if (conversations.length === 0) return <><PageHeader title="Messages" /><EmptyState title="No conversations" action="Refresh" onAction={load} /></>
  const active = conversations.find((conversation) => conversation.id === selected) ?? conversations[0]
  const sendMsg = () => {
    const text = draft.trim()
    if (!text || !active) return
    setSentByThread((cur) => ({ ...cur, [active.id]: [...(cur[active.id] ?? []), text] }))
    setDraft('')
  }

  return (
    <>
      <PageHeader title="Messages" eyebrow="Conversations and support" />
      <div className="message-layout">
        <Card className="conversation-list">
          {conversations.map((conversation) => (
            <button key={conversation.id} className={`conversation ${selected === conversation.id ? 'active' : ''}`} onClick={() => setSelected(conversation.id)}>
              <Avatar name={conversation.contact} />
              <div><strong>{conversation.contact}</strong><p>{conversation.subject}</p><span>{conversation.lastMessage}</span></div>
              {conversation.state === 'Unread' && <Badge appearance="filled" color="danger">Unread</Badge>}
            </button>
          ))}
        </Card>
        <Card className="thread">
          <div className="thread-header">
            <Avatar name={active?.contact ?? 'Support'} />
            <div><strong>{active?.contact}</strong><p>{active?.subject}</p></div>
          </div>
          <div className="thread-body">
            <div className="bubble incoming">{active?.lastMessage}</div>
            {(sentByThread[active.id] ?? []).map((msg, i) => (
              <div key={i} className="bubble outgoing">{msg}</div>
            ))}
          </div>
          <div className="thread-input">
            <Input
              value={draft}
              onChange={(_, d) => setDraft(d.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') sendMsg() }}
              placeholder="Write a message"
            />
            <Button appearance="primary" onClick={sendMsg}>Send</Button>
          </div>
        </Card>
      </div>
    </>
  )
}

function ThankYouToast() {
  const [message, setMessage] = useState('')
  const timerRef = useRef<number | null>(null)
  useEffect(() => {
    const show = (event: Event) => {
      setMessage((event as CustomEvent<string>).detail || 'Thank you!')
      if (timerRef.current) window.clearTimeout(timerRef.current)
      timerRef.current = window.setTimeout(() => setMessage(''), 3800)
    }
    window.addEventListener('studenthub-thank', show)
    return () => {
      window.removeEventListener('studenthub-thank', show)
      if (timerRef.current) window.clearTimeout(timerRef.current)
    }
  }, [])
  return message ? (
    <div className="thank-toast" role="status" aria-live="polite">
      <CheckmarkCircleRegular />
      <span>{message}</span>
    </div>
  ) : null
}

function StudentSafetyFooter({ navigate }: { navigate: (path: string) => void }) {
  const links = [
    { label: 'National Emergency', value: '112', href: 'tel:112' },
    { label: 'Police', value: '100', href: 'tel:100' },
    { label: 'Women Helpline', value: '1091', href: 'tel:1091' },
    { label: 'Child Helpline', value: '1098', href: 'tel:1098' },
  ]
  return (
    <footer className="student-safety-footer">
      <div className="student-safety-footer__brand">
        <span className="brand-mark"><HatGraduationRegular /></span>
        <div><strong>StudentHub</strong><p>Student living, dining, support and safety in one campus ecosystem.</p></div>
      </div>
      <div className="student-safety-footer__grid">
        <section>
          <h3>Explore</h3>
          <button type="button" className="footer-link-btn" onClick={() => navigate('/hostels')}>Find rooms</button>
          <button type="button" className="footer-link-btn" onClick={() => navigate('/roommates')}>Find roommates</button>
          <button type="button" className="footer-link-btn" onClick={() => navigate('/mess')}>Mess and dining</button>
          <button type="button" className="footer-link-btn" onClick={() => navigate('/marketplace')}>Student marketplace</button>
        </section>
        <section>
          <h3>Safety resources</h3>
          <a href="https://cybercrime.gov.in" target="_blank" rel="noreferrer">National Cyber Crime Portal</a>
          <a href="https://www.ncw.gov.in" target="_blank" rel="noreferrer">National Commission for Women</a>
          <a href="https://www.indiacode.nic.in" target="_blank" rel="noreferrer">India Code and citizen resources</a>
        </section>
        <section>
          <h3>Human help</h3>
          {links.map((link) => <a key={link.value} href={link.href}><span>{link.label}</span><strong>{link.value}</strong></a>)}
        </section>
      </div>
      <div className="student-safety-footer__bottom">
        <span>© 2026 StudentHub</span>
        <span>For emergencies, call 112 or contact local authorities.</span>
      </div>
    </footer>
  )
}

function LoginView({ onLogin, onCreate }: { onLogin: (email: string, password: string) => Promise<void>; onCreate: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async () => {
    setBusy(true)
    setError('')
    try {
      await onLogin(email, password)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="auth-page">
      <Card className="auth-card">
        <div className="brand auth-brand"><span className="brand-mark"><HatGraduationRegular /></span><strong>StudentHub</strong></div>
        <h1>Welcome back</h1>
        <p>Sign in to your student services account.</p>
        <Field label="Email"><Input type="email" value={email} onChange={(_, data) => setEmail(data.value)} /></Field>
        <Field label="Password"><Input type="password" value={password} onChange={(_, data) => setPassword(data.value)} onKeyDown={(e) => { if (e.key === 'Enter' && email && password.length >= 6) void submit() }} /></Field>
        {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
        <Button appearance="primary" disabled={busy || !email || password.length < 6} onClick={submit}>{busy ? 'Signing in…' : 'Sign in'}</Button>
        <Button appearance="subtle" onClick={onCreate}>Create account</Button>
      </Card>
    </div>
  )
}

function CreateAccountView({ onCreated, onCancel }: { onCreated: (user: User) => Promise<void>; onCancel: () => void }) {
  const [name, setName] = useState('')
  const [nameTouched, setNameTouched] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<User['role']>('student')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async () => {
    setNameTouched(true)
    if (!name || !email.includes('@') || password.length < 6) {
      setError('Enter a name, valid email, and password of at least 6 characters.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const created = await api.createAccount({ name, email, password, role })
      await onCreated(created)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'This account could not be created.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="auth-page">
      <Card className="auth-card">
        <div className="brand auth-brand"><span className="brand-mark"><HatGraduationRegular /></span><strong>StudentHub</strong></div>
        <h1>Create account</h1>
        <p>Join StudentHub as a student, seller, or service owner.</p>
        <Field label="Account type">
          <select className="native-select" value={role} onChange={(event) => setRole(event.target.value as User['role'])}>
            <option value="student">Student</option>
            <option value="hostel_owner">Room / hostel owner</option>
            <option value="mess_owner">Mess owner</option>
            <option value="seller">Seller</option>
          </select>
        </Field>
        <Field label="Full name" validationState={nameTouched && !name ? 'warning' : 'none'} validationMessage={nameTouched && !name ? 'Full name is required' : undefined}>
          <Input value={name} onBlur={() => setNameTouched(true)} onChange={(_, data) => setName(data.value)} />
        </Field>
        <Field label="Email"><Input type="email" value={email} onChange={(_, data) => setEmail(data.value)} /></Field>
        <Field label="Password"><Input type="password" value={password} onChange={(_, data) => setPassword(data.value)} /></Field>
        {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
        <Button appearance="primary" disabled={busy} onClick={submit}>{busy ? 'Creating…' : 'Create account'}</Button>
        <Button appearance="subtle" icon={<DismissRegular />} onClick={onCancel}>Back to sign in</Button>
      </Card>
    </div>
  )
}

export default App
