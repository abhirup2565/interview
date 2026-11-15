import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router'

import type { PipecatClient } from '@pipecat-ai/client-js'

import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/common/Button'
import { Spinner } from '@/components/common/Spinner'
import { CLOSED_LINK_MESSAGES, endedMessage } from '@/features/calls/call-messages'
import { callsApi, CallLinkError, type CallLink } from '@/services/api/calls'

/**
 * The candidate's screening call, opened from the emailed link /call/:token. No sign-in: the token is
 * the key. Flow: the link is checked → consent → microphone → the call (browser ⇄ WebSocket ⇄
 * comms_and_voice ⇄ Gemini Live) → ended (the link is checked again to say what happens next).
 *
 * Only words are kept (a transcript), no audio. The page shows no transcript: the candidate talks.
 */
type Phase =
  | { name: 'checking' }
  | { name: 'error'; message: string }
  | { name: 'closed'; link: CallLink }
  | { name: 'consent'; link: CallLink }
  | { name: 'mic-denied'; link: CallLink }
  | { name: 'connecting'; link: CallLink }
  | { name: 'in-call'; link: CallLink }
  | { name: 'ended'; title: string; body: string }

export function CandidateCallPage() {
  const { token = '' } = useParams()
  // Set once the candidate acts (consent onwards); before that the page follows the link check.
  const [callPhase, setPhase] = useState<Phase | null>(null)
  const [botSpeaking, setBotSpeaking] = useState(false)
  const [userSpeaking, setUserSpeaking] = useState(false)
  const clientRef = useRef<PipecatClient | null>(null)
  const audioRef = useRef<HTMLAudioElement>(null)
  const reachedCallRef = useRef(false)
  const endedRef = useRef(false)

  const linkQuery = useQuery({
    queryKey: ['call-link', token],
    queryFn: () => callsApi.getLink(token),
    retry: false,
    staleTime: Infinity, // checked again only after a call (afterCall)
    refetchOnWindowFocus: false,
  })
  const linkPhase: Phase = linkQuery.isPending
    ? { name: 'checking' }
    : linkQuery.isError
      ? {
          name: 'error',
          message: linkQuery.error instanceof CallLinkError ? linkQuery.error.message : 'The link could not be checked.',
        }
      : linkQuery.data.state === 'OPEN'
        ? { name: 'consent', link: linkQuery.data }
        : { name: 'closed', link: linkQuery.data }
  const phase = callPhase ?? linkPhase
  const retry = async () => {
    await linkQuery.refetch()
  }

  // Leaving the page hangs up.
  useEffect(() => () => void clientRef.current?.disconnect(), [])

  const afterCall = useCallback(async () => {
    if (endedRef.current) return
    endedRef.current = true
    setBotSpeaking(false)
    setUserSpeaking(false)
    try {
      const link = await callsApi.getLink(token)
      setPhase({ name: 'ended', ...endedMessage(link.state, reachedCallRef.current) })
    } catch {
      setPhase({ name: 'ended', ...endedMessage('OPEN', reachedCallRef.current) })
    }
  }, [token])

  const start = async (link: CallLink) => {
    // Ask for the microphone first, so a refusal is explained before anything connects.
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      stream.getTracks().forEach((track) => track.stop())
    } catch {
      setPhase({ name: 'mic-denied', link })
      return
    }
    setPhase({ name: 'connecting', link })
    reachedCallRef.current = false
    endedRef.current = false
    // Loaded only here: the voice client isn't needed until the call starts.
    const [{ PipecatClient }, { WebSocketTransport }] = await Promise.all([
      import('@pipecat-ai/client-js'),
      import('@pipecat-ai/websocket-transport'),
    ])
    const client = new PipecatClient({
      transport: new WebSocketTransport(),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onBotReady: () => {
          reachedCallRef.current = true
          setPhase({ name: 'in-call', link })
        },
        onBotStartedSpeaking: () => setBotSpeaking(true),
        onBotStoppedSpeaking: () => setBotSpeaking(false),
        onUserStartedSpeaking: () => setUserSpeaking(true),
        onUserStoppedSpeaking: () => setUserSpeaking(false),
        onTrackStarted: (track, participant) => {
          if (!participant?.local && track.kind === 'audio' && audioRef.current) {
            audioRef.current.srcObject = new MediaStream([track])
          }
        },
        onDisconnected: () => void afterCall(),
      },
    })
    clientRef.current = client
    try {
      await client.initDevices()
      await client.connect({ wsUrl: callsApi.wsUrl(token) })
    } catch {
      void client.disconnect()
      void afterCall()
    }
  }

  const hangUp = () => void clientRef.current?.disconnect()

  return (
    <div className="flex min-h-full items-center justify-center bg-gradient-to-br from-brand-50 via-white to-slate-100 px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 flex justify-center">
          <Logo />
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <PhaseView phase={phase} botSpeaking={botSpeaking} userSpeaking={userSpeaking} onStart={start} onHangUp={hangUp} onRetry={retry} />
        </div>
        <audio ref={audioRef} autoPlay />
      </div>
    </div>
  )
}

function PhaseView({
  phase,
  botSpeaking,
  userSpeaking,
  onStart,
  onHangUp,
  onRetry,
}: {
  phase: Phase
  botSpeaking: boolean
  userSpeaking: boolean
  onStart: (link: CallLink) => Promise<void>
  onHangUp: () => void
  onRetry: () => Promise<void>
}) {
  switch (phase.name) {
    case 'checking':
      return (
        <p className="flex items-center gap-2 text-sm text-slate-600">
          <Spinner /> Checking your link…
        </p>
      )
    case 'error':
      return (
        <Message title="Something went wrong" body={phase.message}>
          <Button variant="secondary" onClick={() => void onRetry()}>
            Try again
          </Button>
        </Message>
      )
    case 'closed': {
      const { title, body } = CLOSED_LINK_MESSAGES[phase.link.state as Exclude<CallLink['state'], 'OPEN'>]
      return <Message title={title} body={body} />
    }
    case 'consent':
    case 'mic-denied':
      return (
        <div className="space-y-4">
          <h1 className="text-xl font-semibold text-slate-900">Screening call</h1>
          {phase.link.job_title && (
            <p className="text-sm text-slate-700">
              For your application: <span className="font-medium">{phase.link.job_title}</span>
            </p>
          )}
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
            <li>You will talk with an AI assistant, by voice, for about 10 minutes.</li>
            <li>It asks the recruitment team's questions and can answer some of yours about the role.</li>
            <li>A written transcript of the call is kept for the recruitment team. The audio is not recorded.</li>
            <li>A person from the team reviews the call. The AI does not make any decision.</li>
            <li>You can end the call any time and come back with this link before it expires.</li>
          </ul>
          {phase.link.expires_at && (
            <p className="text-xs text-slate-500">Link valid until {new Date(phase.link.expires_at).toLocaleString()}.</p>
          )}
          {phase.name === 'mic-denied' && (
            <p role="alert" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
              The call needs your microphone. Please allow microphone access for this site in your browser, then try
              again.
            </p>
          )}
          <Button className="w-full" onClick={() => void onStart(phase.link)}>
            I agree, start the call
          </Button>
        </div>
      )
    case 'connecting':
      return (
        <p className="flex items-center gap-2 text-sm text-slate-600">
          <Spinner /> Connecting to the call…
        </p>
      )
    case 'in-call':
      return (
        <div className="space-y-6 text-center">
          <h1 className="text-xl font-semibold text-slate-900">You're on the call</h1>
          <div
            role="status"
            className={`mx-auto flex size-28 items-center justify-center rounded-full text-sm font-medium transition-colors ${
              botSpeaking ? 'bg-brand-600 text-white' : userSpeaking ? 'bg-emerald-500 text-white' : 'bg-slate-100 text-slate-600'
            }`}
          >
            {botSpeaking ? 'Speaking' : userSpeaking ? 'Listening…' : 'Your turn'}
          </div>
          <p className="text-sm text-slate-600">Speak naturally. You can interrupt the assistant at any time.</p>
          <Button variant="secondary" className="w-full" onClick={onHangUp}>
            End call
          </Button>
        </div>
      )
    case 'ended':
      return <Message title={phase.title} body={phase.body} />
  }
}

function Message({ title, body, children }: { title: string; body: string; children?: ReactNode }) {
  return (
    <div className="space-y-3">
      <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
      <p className="text-sm text-slate-600">{body}</p>
      {children}
    </div>
  )
}
