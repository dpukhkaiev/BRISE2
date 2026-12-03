// jsdom has no `visualViewport`, which Vuetify's menus read to position themselves. This stub, installed for all specs
// through `setupFiles` (vite.config.ts), is the window's size without an offset or a zoom.
Object.defineProperty(window, 'visualViewport', {
    configurable: true,
    value: Object.assign(new EventTarget(), {
        width: window.innerWidth,
        height: window.innerHeight,
        offsetLeft: 0,
        offsetTop: 0,
        pageLeft: 0,
        pageTop: 0,
        scale: 1
    })
})
