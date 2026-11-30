import { useCallback, useEffect, useRef, useState } from 'react'
import { Badge, Button, Card, Input, MessageBar, MessageBarBody, Spinner } from '@fluentui/react-components'
import { api } from '../api'
import { useLocationContext } from '../context/LocationContext'
import type {
  AIChatMessResult,
  AIChatResponse,
  AIChatRoomResult,
  LivingCombination,
  Product,
  Roommate,
} from '../types/entities'

interface ChatEntry {
  id: string
  role: 'user' | 'bot'
  text: string
  data?: AIChatResponse
  isError?: boolean
  failedPrompt?: string
}

const INITIAL_PROMPTS = [
  'Find a room in Kanpur under 5000 with Wi-Fi',
  'Find a roommate who enjoys cricket, gaming and coding',
  'Find a vegetarian mess near campus under 3000',
  'Find the best complete living combination under 12000',
]

function RoomResultCard({ room, onNavigate }: { room: AIChatRoomResult; onNavigate: (path: string) => void }) {
  return (
    <div className="ai-card">
      <div className="ai-card__head">
        <div>
          <strong>{room.name}</strong>
          <small>{room.roomType} · Room {room.roomNumber} · {room.location} ({room.distanceKm.toFixed(1)} km)</small>
        </div>
        <Badge appearance="filled" color="success">₹{room.monthlyRent.toLocaleString('en-IN')}/mo</Badge>
      </div>
      <div className="ai-card__meta">
        <Badge appearance="tint" color={room.isAvailable ? 'success' : 'warning'}>{room.availability}</Badge>
        <Badge appearance="tint" color={room.safetyScore >= 85 ? 'success' : 'informative'}>Safety {room.safetyScore}/100</Badge>
        {room.verified && <Badge appearance="tint" color="informative">Verified</Badge>}
      </div>
      {room.amenities.length > 0 && (
        <div className="ai-card__chips">
          {room.amenities.slice(0, 5).map((a) => <span key={a} className="amenity-chip">{a}</span>)}
        </div>
      )}
      {room.safetyFeatures.length > 0 && (
        <small className="ai-card__safety">Safety: {room.safetyFeatures.slice(0, 3).join(' · ')}</small>
      )}
      {room.whyMatches.length > 0 && (
        <ul className="ai-card__reasons">
          {room.whyMatches.slice(0, 3).map((reason, idx) => <li key={idx}>{reason}</li>)}
        </ul>
      )}
      {room.differences && room.differences.length > 0 && (
        <small className="ai-card__diff">Difference: {room.differences.join('; ')}</small>
      )}
      <div className="ai-card__actions">
        <Button size="small" appearance="subtle" onClick={() => onNavigate('/hostels')}>Open Find Rooms</Button>
      </div>
    </div>
  )
}

function RoommateResultCard({ roommate, onNavigate }: { roommate: Roommate; onNavigate: (path: string) => void }) {
  const score = roommate.compatibilityScore ?? roommate.match
  return (
    <div className="ai-card">
      <div className="ai-card__head">
        <div>
          <strong>{roommate.name}</strong>
          <small>{roommate.course} · {roommate.budget}</small>
        </div>
        <Badge appearance="filled" color={score >= 75 ? 'success' : 'warning'}>{score}% match</Badge>
      </div>
      <div className="ai-card__chips">
        {roommate.sleep && <span className="amenity-chip">{roommate.sleep}</span>}
        {roommate.study && <span className="amenity-chip">{roommate.study}</span>}
        {roommate.diet && <span className="amenity-chip">{roommate.diet}</span>}
        {roommate.cleanliness && <span className="amenity-chip">{roommate.cleanliness}</span>}
      </div>
      {roommate.sharedInterests && roommate.sharedInterests.length > 0 && (
        <small className="ai-card__safety">Shared interests: {roommate.sharedInterests.join(', ')}</small>
      )}
      {roommate.hobbies && roommate.hobbies.length > 0 && (
        <small className="ai-card__sub">Hobbies: {roommate.hobbies.join(', ')}</small>
      )}
      {roommate.reasons && roommate.reasons.length > 0 && (
        <ul className="ai-card__reasons">
          {roommate.reasons.slice(0, 3).map((r, idx) => <li key={idx}>{r}</li>)}
        </ul>
      )}
      <div className="ai-card__actions">
        <Button size="small" appearance="subtle" onClick={() => onNavigate('/roommates')}>Open Roommates</Button>
      </div>
    </div>
  )
}

function MessResultCard({ mess, onNavigate }: { mess: AIChatMessResult; onNavigate: (path: string) => void }) {
  return (
    <div className="ai-card">
      <div className="ai-card__head">
        <div>
          <strong>{mess.name}</strong>
          <small>{mess.location} · {mess.distanceKm.toFixed(1)} km · ★ {mess.rating.toFixed(1)}</small>
        </div>
        <Badge appearance="filled" color="success">₹{mess.monthlyCost.toLocaleString('en-IN')}/mo</Badge>
      </div>
      <div className="ai-card__meta">
        <Badge appearance="tint" color={mess.dietType.toLowerCase() === 'vegetarian' ? 'success' : 'informative'}>{mess.dietType}</Badge>
        <Badge appearance="tint">{mess.mealOptions.join(' / ')}</Badge>
        <Badge appearance="tint">₹{mess.perMealPrice}/plate</Badge>
      </div>
      <small className="ai-card__sub">{mess.menu}</small>
      {mess.whyMatches.length > 0 && (
        <ul className="ai-card__reasons">
          {mess.whyMatches.slice(0, 3).map((r, idx) => <li key={idx}>{r}</li>)}
        </ul>
      )}
      {mess.reviews && mess.reviews.length > 0 && (
        <small className="ai-card__safety">Review: &ldquo;{mess.reviews[0].comment}&rdquo; ({mess.reviews[0].rating}/5)</small>
      )}
      <div className="ai-card__actions">
        <Button size="small" appearance="subtle" onClick={() => onNavigate('/mess')}>Open Mess Menu</Button>
      </div>
    </div>
  )
}

function CombinationResultCard({ combo, onNavigate }: { combo: LivingCombination; onNavigate: (path: string) => void }) {
  return (
    <div className="ai-card ai-card--combo">
      <div className="ai-card__head">
        <div>
          <strong>{combo.room.name} + {combo.roommate.name} + {combo.mess.name}</strong>
          <small>
            {combo.room.area}
            {combo.room.distanceKm !== undefined ? ` · ${combo.room.distanceKm.toFixed(1)} km` : ''}
            {' '}· Safety {combo.safetyScore}/100 · Roommate {combo.roommate.match}%
          </small>
        </div>
        <Badge appearance="filled" color="success">Score {combo.decisionScore}/100</Badge>
      </div>

      <div className="ai-combo-breakdown">
        <div><span>Room</span><b>₹{combo.monthlyCost.room.toLocaleString('en-IN')}</b></div>
        <div><span>Mess ({combo.mess.dietType ?? 'Plan'})</span><b>₹{combo.monthlyCost.mess.toLocaleString('en-IN')}</b></div>
        <div><span>Transport</span><b>₹{combo.monthlyCost.transport.toLocaleString('en-IN')}</b></div>
        <div><span>Essentials</span><b>₹{combo.monthlyCost.essentials.toLocaleString('en-IN')}</b></div>
        <div className="ai-combo-breakdown__total">
          <span>Total / month</span>
          <strong>₹{combo.monthlyCost.total.toLocaleString('en-IN')}</strong>
        </div>
      </div>

      {combo.remainingBudget !== null && combo.remainingBudget !== undefined && (
        <Badge appearance="tint" color={combo.remainingBudget >= 0 ? 'success' : 'warning'}>
          {combo.remainingBudget >= 0
            ? `Remaining budget: ₹${combo.remainingBudget.toLocaleString('en-IN')}/mo`
            : `Over budget by ₹${Math.abs(combo.remainingBudget).toLocaleString('en-IN')}/mo`}
        </Badge>
      )}

      {combo.whySelected && combo.whySelected.length > 0 && (
        <ul className="ai-card__reasons">
          {combo.whySelected.slice(0, 3).map((r, idx) => <li key={idx}>{r}</li>)}
        </ul>
      )}
      <div className="ai-card__actions">
        <Button size="small" appearance="subtle" onClick={() => onNavigate('/hostels')}>View Rooms</Button>
        <Button size="small" appearance="subtle" onClick={() => onNavigate('/mess')}>Mess Plans</Button>
      </div>
    </div>
  )
}

function ProductResultCard({ product, onNavigate }: { product: Product; onNavigate: (path: string) => void }) {
  return (
    <div className="ai-card">
      <div className="ai-card__head">
        <div>
          <strong>{product.title}</strong>
          <small>{product.condition} · {product.location} · {product.stock} in stock</small>
        </div>
        <Badge appearance="filled" color="informative">₹{product.price.toLocaleString('en-IN')}</Badge>
      </div>
      <div className="ai-card__actions">
        <Button size="small" appearance="subtle" onClick={() => onNavigate('/marketplace')}>Open Marketplace</Button>
      </div>
    </div>
  )
}

export function AIChatWidget({ onNavigate }: { onNavigate: (path: string) => void }) {
  const { location } = useLocationContext()
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [conversationId, setConversationId] = useState(() => `chat-${Date.now()}`)
  const [messages, setMessages] = useState<ChatEntry[]>([
    {
      id: 'welcome',
      role: 'bot',
      text: 'Tell me your budget, city or campus, amenities, roommate hobbies/sleep/diet, or ask for a complete living combination.',
    },
  ])
  const scrollRef = useRef<HTMLDivElement | null>(null)

  const sendMessage = useCallback(
    async (rawText: string, resetFlag = false) => {
      const text = rawText.trim()
      if (!text || busy) return
      setMessage('')
      setBusy(true)
      const userId = `u-${Date.now()}`
      setMessages((current) => [...current, { id: userId, role: 'user', text }])

      try {
        const res = await api.aiChat({
          message: text,
          conversationId,
          reset: resetFlag,
          activeLocation: location.label,
        })
        setMessages((current) => [
          ...current,
          {
            id: `b-${Date.now()}`,
            role: 'bot',
            text: res.reply,
            data: res,
          },
        ])
      } catch (err) {
        setMessages((current) => [
          ...current,
          {
            id: `err-${Date.now()}`,
            role: 'bot',
            text: err instanceof Error ? err.message : 'Unable to reach StudentHub AI right now.',
            isError: true,
            failedPrompt: text,
          },
        ])
      } finally {
        setBusy(false)
      }
    },
    [busy, conversationId, location.label],
  )

  useEffect(() => {
    const openAssistant = (event: Event) => {
      setOpen(true)
      const prompt = (event as CustomEvent<string>).detail
      if (prompt) {
        void sendMessage(prompt)
      }
    }
    window.addEventListener('studenthub-ai-open', openAssistant)
    return () => window.removeEventListener('studenthub-ai-open', openAssistant)
  }, [sendMessage])

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages, busy, open])

  const resetChat = () => {
    setConversationId(`chat-${Date.now()}`)
    setMessages([
      {
        id: 'welcome-reset',
        role: 'bot',
        text: 'Started a fresh conversation. Ask about rooms, roommates, mess services, or your best living combination.',
      },
    ])
  }

  const lastSuggestions = [...messages].reverse().find((m) => m.data?.suggestions?.length)?.data?.suggestions

  return (
    <div className="ai-bot">
      <button className="ai-bot__toggle" onClick={() => setOpen((value) => !value)} aria-label="Open AI assistant">
        <span>AI</span><small>Ask</small>
      </button>
      {open && (
        <Card className="ai-bot__panel ai-bot__panel--wide">
          <div className="ai-bot__header">
            <div>
              <span className="ai-bot__status"></span>
              <strong>StudentHub AI</strong>
              <small>Live DB &amp; context-aware</small>
            </div>
            <div className="ai-bot__header-actions">
              <Button size="small" appearance="subtle" onClick={resetChat} disabled={busy}>New chat</Button>
              <Button size="small" appearance="subtle" onClick={() => setOpen(false)}>Close</Button>
            </div>
          </div>

          <div className="ai-bot__prompts">
            {(lastSuggestions && lastSuggestions.length > 0 ? lastSuggestions : INITIAL_PROMPTS).map((prompt) => (
              <button key={prompt} type="button" onClick={() => void sendMessage(prompt)} disabled={busy}>
                {prompt}
              </button>
            ))}
          </div>

          <div className="ai-bot__messages" ref={scrollRef}>
            {messages.map((item) => (
              <div key={item.id} className={`ai-turn ${item.role === 'bot' ? 'ai-turn--bot' : 'ai-turn--user'}`}>
                <div className={`bubble ${item.role === 'bot' ? 'incoming' : 'outgoing'}`}>
                  {item.isError ? (
                    <MessageBar intent="error">
                      <MessageBarBody>
                        {item.text}{' '}
                        {item.failedPrompt && (
                          <Button size="small" appearance="secondary" onClick={() => void sendMessage(item.failedPrompt!)}>
                            Retry
                          </Button>
                        )}
                      </MessageBarBody>
                    </MessageBar>
                  ) : (
                    <span>{item.text}</span>
                  )}
                </div>

                {item.data && (
                  <div className="ai-results-stack">
                    {item.data.warnings?.map((warn, wIdx) => (
                      <MessageBar key={wIdx} intent="warning"><MessageBarBody>{warn}</MessageBarBody></MessageBar>
                    ))}

                    {item.data.combinations.length > 0 && (
                      <div className="ai-results-group">
                        <span className="ai-results-label">Complete Living Combinations</span>
                        {item.data.combinations.slice(0, 2).map((combo) => (
                          <CombinationResultCard key={combo.id} combo={combo} onNavigate={onNavigate} />
                        ))}
                      </div>
                    )}

                    {item.data.rooms.length > 0 && (
                      <div className="ai-results-group">
                        <span className="ai-results-label">Matching Rooms</span>
                        {item.data.rooms.slice(0, 3).map((room) => (
                          <RoomResultCard key={`${room.id}-${room.roomNumber}`} room={room} onNavigate={onNavigate} />
                        ))}
                      </div>
                    )}

                    {item.data.roommates.length > 0 && (
                      <div className="ai-results-group">
                        <span className="ai-results-label">Compatible Roommates</span>
                        {item.data.roommates.slice(0, 3).map((rm) => (
                          <RoommateResultCard key={rm.id} roommate={rm} onNavigate={onNavigate} />
                        ))}
                      </div>
                    )}

                    {item.data.messOptions.length > 0 && (
                      <div className="ai-results-group">
                        <span className="ai-results-label">Mess Services</span>
                        {item.data.messOptions.slice(0, 3).map((m) => (
                          <MessResultCard key={m.id} mess={m} onNavigate={onNavigate} />
                        ))}
                      </div>
                    )}

                    {item.data.products.length > 0 && (
                      <div className="ai-results-group">
                        <span className="ai-results-label">Marketplace Products</span>
                        {item.data.products.slice(0, 3).map((p) => (
                          <ProductResultCard key={p.id} product={p} onNavigate={onNavigate} />
                        ))}
                      </div>
                    )}

                    {item.data.alternatives.length > 0 && item.data.rooms.length === 0 && item.data.messOptions.length === 0 && item.data.combinations.length === 0 && item.data.roommates.length === 0 && (
                      <div className="ai-results-group">
                        <span className="ai-results-label">Closest Alternatives</span>
                        {item.data.alternatives.slice(0, 2).map((alt, aIdx) => {
                          if ('monthlyCost' in alt && 'room' in alt) {
                            return <CombinationResultCard key={`alt-c-${aIdx}`} combo={alt as unknown as LivingCombination} onNavigate={onNavigate} />
                          }
                          if ('monthlyRent' in alt) {
                            return <RoomResultCard key={`alt-r-${aIdx}`} room={alt as unknown as AIChatRoomResult} onNavigate={onNavigate} />
                          }
                          if ('perMealPrice' in alt) {
                            return <MessResultCard key={`alt-m-${aIdx}`} mess={alt as unknown as AIChatMessResult} onNavigate={onNavigate} />
                          }
                          return null
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
            {busy && (
              <div className="ai-turn ai-turn--bot">
                <div className="bubble incoming ai-loading-bubble">
                  <Spinner size="tiny" />
                  <span>Analyzing requirements &amp; searching StudentHub database…</span>
                </div>
              </div>
            )}
          </div>

          <div className="ai-bot__input">
            <Input
              value={message}
              onChange={(_, data) => setMessage(data.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') void sendMessage(message)
              }}
              placeholder="Ask about rooms, roommates, mess, or budget..."
              disabled={busy}
            />
            <Button appearance="primary" onClick={() => void sendMessage(message)} disabled={busy || !message.trim()}>
              {busy ? 'Sending…' : 'Send'}
            </Button>
          </div>
        </Card>
      )}
    </div>
  )
}
