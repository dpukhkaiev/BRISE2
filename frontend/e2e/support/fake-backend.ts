import { expect } from '@playwright/test'
import type { Page, WebSocketRoute } from '@playwright/test'

// One STOMP frame: its command, its headers (unescaped) and its body.
export interface StompFrame {
    command: string
    headers: Record<string, string>
    body: string
}

// STOMP 1.2 escapes the header lines of every frame but CONNECT and CONNECTED
const unescapeHeader = (value: string): string =>
    value.replace(/\\([rnc\\])/g, (_, c: string) => ({ r: '\r', n: '\n', c: ':', '\\': '\\' })[c] ?? c)
const escapeHeader = (value: string): string =>
    value.replace(/\\/g, '\\\\').replace(/\r/g, '\\r').replace(/\n/g, '\\n').replace(/:/g, '\\c')

function parseFrame(text: string): StompFrame {
    const separator = text.indexOf('\n\n')
    const head = separator < 0 ? text : text.slice(0, separator)
    const body = separator < 0 ? '' : text.slice(separator + 2)
    const [command, ...lines] = head.split('\n').map(line => line.replace(/\r$/, ''))
    const escaped = command !== 'CONNECT' && command !== 'CONNECTED'
    const headers: Record<string, string> = {}
    for (const line of lines) {
        const colon = line.indexOf(':')
        if (colon < 0) continue
        const name = line.slice(0, colon)
        // the first occurrence of a repeated header is the one that counts (STOMP 1.2)
        if (!(name in headers)) {
            headers[name] = escaped ? unescapeHeader(line.slice(colon + 1)) : line.slice(colon + 1)
        }
    }
    return { command, headers, body }
}

function frameText(command: string, headers: Record<string, string>, body = ''): string {
    const lines = Object.entries(headers).map(([name, value]) => `${escapeHeader(name)}:${escapeHeader(value)}`)
    return `${command}\n${lines.join('\n')}\n\n${body}\0`
}

/**
 * Stands in for the backend, the event service and main-node, on the app's WebSocket (`page.routeWebSocket`): the
 * app's own STOMP client talks to the test, and the page never reaches a real broker. It answers CONNECT, records the
 * subscriptions and the frames the app sends, and sends events to a subscription as main-node's events arrive (a
 * `message_subtype` header and a JSON body, which the caller gives as text). The app's requests (SEND) are recorded
 * and not answered.
 *
 * Attach it before the page opens the app: `const backend = await FakeBackend.attach(page)`.
 */
export class FakeBackend {
    // the SEND frames of the app, in order, over every connection
    readonly sent: StompFrame[] = []
    private socket: WebSocketRoute | null = null
    // destination -> subscription id, of the current connection
    private subscriptions = new Map<string, string>()
    private messageId = 0

    private constructor() {}

    static async attach(page: Page): Promise<FakeBackend> {
        const backend = new FakeBackend()
        // the app's URL is ws://<host>:<port>/ws, host and port from its build (.env)
        await page.routeWebSocket(/\/ws$/, socket => backend.accept(socket))
        return backend
    }

    // resolves once the app has subscribed to `destination` on its current connection
    async subscribed(destination: string): Promise<void> {
        await expect.poll(() => this.subscriptions.has(destination), {
            message: `the app subscribes to ${destination}`
        }).toBe(true)
    }

    // sends an event to the app's subscription of `destination`, as main-node's events arrive: `body` is the JSON text
    send(destination: string, messageSubtype: string, body: string): void {
        const subscription = this.subscriptions.get(destination)
        if (!this.socket || subscription === undefined) {
            throw new Error(`the app has not subscribed to ${destination}: wait for subscribed() first`)
        }
        this.socket.send(frameText('MESSAGE', {
            subscription,
            'message-id': String(++this.messageId),
            destination,
            message_subtype: messageSubtype,
            'content-type': 'application/json',
            'content-length': String(Buffer.byteLength(body, 'utf8'))
        }, body))
    }

    // the requests the app has sent to `destination`
    sentTo(destination: string): StompFrame[] {
        return this.sent.filter(frame => frame.headers.destination === destination)
    }

    private accept(socket: WebSocketRoute): void {
        // a new connection (the app reconnected, or the page reloaded) starts without subscriptions
        this.socket = socket
        this.subscriptions = new Map()
        socket.onMessage(message => {
            const text = typeof message === 'string' ? message : message.toString('utf8')
            // a WebSocket message holds whole frames, each ended by NUL; a bare EOL is a heart-beat
            for (const chunk of text.split('\0')) {
                const frameSource = chunk.replace(/^(\r?\n)+/, '')
                if (frameSource) this.receive(socket, parseFrame(frameSource))
            }
        })
    }

    private receive(socket: WebSocketRoute, frame: StompFrame): void {
        switch (frame.command) {
            case 'CONNECT':
            case 'STOMP':
                // heart-beat 0,0: neither side sends heart-beats, so a slow test cannot time the connection out
                socket.send(frameText('CONNECTED', { version: '1.2', 'heart-beat': '0,0' }))
                break
            case 'SUBSCRIBE':
                this.subscriptions.set(frame.headers.destination, frame.headers.id)
                break
            case 'UNSUBSCRIBE':
                for (const [destination, id] of this.subscriptions) {
                    if (id === frame.headers.id) this.subscriptions.delete(destination)
                }
                break
            case 'SEND':
                this.sent.push(frame)
                break
        }
        if (frame.headers.receipt !== undefined) {
            socket.send(frameText('RECEIPT', { 'receipt-id': frame.headers.receipt }))
        }
    }
}
