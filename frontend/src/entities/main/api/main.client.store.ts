import { stompClient } from '../../../shared/api/stomp.client'
import { RxStompRPC } from '@stomp/rx-stomp'
import { firstValueFrom, throwError, timeout } from 'rxjs';
import { parseJsonWithInfinity, stringifyWithInfinity } from '../../../shared/lib'

// return a promise

const rxStompRPC = new RxStompRPC(stompClient)
export function startMain(description: any): void {
    const myServiceEndPoint = '/queue/main_start_queue';
    const request = stringifyWithInfinity({ "Method": "GET", "Description": description })
    const headers = { 'body_type': 'json' }
    // stompClient.publish({destination: myServiceEndPoint, body: request, headers})  
    // firstValueFrom instead of toPromise (deprecated) 
    console.log('startMain called')
    firstValueFrom(rxStompRPC.rpc({ destination: myServiceEndPoint, body: request, headers })
    ).then(() => console.log('startMain sent'))
        .catch(err => console.error('startMain error: ', err))

}

export function getMainStatus(): void {
    const myServiceEndPoint = '/queue/main_status_queue'
    firstValueFrom(rxStompRPC.rpc({ destination: myServiceEndPoint, body: '' })
    ).catch(err => console.error('getMainStatus error: ', err))
}

export function stopMain(): void {
    const myServiceEndPoint = '/queue/main_stop_queue'
    //stompClient.publish({destination: myServiceEndPoint, body:''}) 
    firstValueFrom(rxStompRPC.rpc({ destination: myServiceEndPoint, body: '' })
    ).catch(err => console.error('stopMain error: ', err))
} 

export async function downloadDump(format = 'pkl'): Promise<any> {
    const myServiceEndPoint = '/queue/main_download_dump_queue'
    const request = `{"format": "${format}"}`
    const response = await firstValueFrom(rxStompRPC.rpc({ destination: myServiceEndPoint, body: request }))
    const object = parseJsonWithInfinity(response.body)
    // decoding the strings
    if (object['status'] === 'ok') {
        object['object'] = atob(object['body'])
    }
    return object
}

// a plot request that has no reply by the timeout is rejected
export const PLOT_REPLY_TIMEOUT_MS = 60_000

export async function calculatePlot(plot: string, payload: any): Promise<any> {
    const myServiceEndPoint = '/queue/main_plot_queue'
    const request = stringifyWithInfinity({ plot, payload })
    const headers = { 'body_type': 'json' }
    const response = await firstValueFrom(rxStompRPC.rpc({ destination: myServiceEndPoint, body: request, headers }).pipe(
        timeout({
            first: PLOT_REPLY_TIMEOUT_MS,
            with: () => throwError(() => new Error(`no reply to the ${plot} plot request within ${PLOT_REPLY_TIMEOUT_MS / 1000} s`))
        })
    ))
    return parseJsonWithInfinity(response.body)
}


// namespace export for importing functions all at once
export const MainClientApi = {
    startMain,
    stopMain,
    getMainStatus,
    downloadDump,
    calculatePlot
}