<template>
  <svg
    class="mb-icon"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="stroke"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-if="name === 'dashboards'">
      <rect x="3" y="3" width="7" height="9" rx="1.5" />
      <rect x="14" y="3" width="7" height="5" rx="1.5" />
      <rect x="14" y="12" width="7" height="9" rx="1.5" />
      <rect x="3" y="16" width="7" height="5" rx="1.5" />
    </template>
    <template v-else-if="name === 'datasources'">
      <ellipse cx="12" cy="5.5" rx="8" ry="3" />
      <path d="M4 5.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" />
      <path d="M4 11.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" />
    </template>
    <template v-else-if="name === 'datasets'">
      <path d="M12 2.5 21 7.5l-9 5-9-5 9-5Z" />
      <path d="m3.8 12.2 8.2 4.6 8.2-4.6" />
      <path d="m3.8 16.7 8.2 4.6 8.2-4.6" />
    </template>
    <template v-else-if="name === 'examples'">
      <path d="M2.5 5.5A2.5 2.5 0 0 1 5 3h7v18H5a2.5 2.5 0 0 0-2.5 2.5V5.5Z" />
      <path d="M21.5 5.5A2.5 2.5 0 0 0 19 3h-7v18h7a2.5 2.5 0 0 1 2.5 2.5V5.5Z" />
    </template>
    <template v-else-if="name === 'assistant'">
      <path d="M12 3.5 13.7 8.3 18.5 10 13.7 11.7 12 16.5 10.3 11.7 5.5 10 10.3 8.3 12 3.5Z" />
      <path d="M18.5 15.5l.85 2.15 2.15.85-2.15.85-.85 2.15-.85-2.15-2.15-.85 2.15-.85.85-2.15Z" />
    </template>
    <template v-else-if="name === 'users'">
      <path d="M16 21v-1.5a4 4 0 0 0-4-4H6.5a4 4 0 0 0-4 4V21" />
      <circle cx="9.25" cy="7.5" r="3.5" />
      <path d="M21.5 21v-1.5a4 4 0 0 0-2.75-3.8" />
      <path d="M15.5 4.13a3.5 3.5 0 0 1 0 6.74" />
    </template>
    <template v-else-if="name === 'audit'">
      <path d="M14.5 2.5H6a2 2 0 0 0-2 2v15a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-5.5-5.5Z" />
      <path d="M14.5 2.5V8H20" />
      <path d="M8.5 13h7" />
      <path d="M8.5 16.5h7" />
      <path d="M8.5 9.5h2.5" />
    </template>
    <template v-else-if="name === 'subs'">
      <path d="m21 3.5-9.75 9.75" />
      <path d="M21 3.5 14.5 21l-3.25-8.25L3 9.5 21 3.5Z" />
    </template>
    <template v-else-if="name === 'settings'">
      <path d="M20.5 7h-9" />
      <path d="M7.5 7h-4" />
      <circle cx="9.5" cy="7" r="2.2" />
      <path d="M3.5 17h9" />
      <path d="M16.5 17h4" />
      <circle cx="14.5" cy="17" r="2.2" />
    </template>
    <template v-else-if="name === 'print'">
      <path d="M6.5 9V3.5h11V9" />
      <path d="M6.5 17.5H4a1.5 1.5 0 0 1-1.5-1.5v-5.5A1.5 1.5 0 0 1 4 9h16a1.5 1.5 0 0 1 1.5 1.5V16a1.5 1.5 0 0 1-1.5 1.5h-2.5" />
      <rect x="6.5" y="14.5" width="11" height="6" rx="1" />
    </template>
    <template v-else-if="name === 'download'">
      <path d="M12 3.5V15" />
      <path d="m6.5 9.5 5.5 5.5L17.5 9.5" />
      <path d="M4 20.5h16" />
    </template>
    <template v-else-if="name === 'link'">
      <path d="M10 14.5a4.5 4.5 0 0 0 6.36.32l3-3a4.5 4.5 0 0 0-6.36-6.36l-1.6 1.6" />
      <path d="M14 9.5a4.5 4.5 0 0 0-6.36-.32l-3 3a4.5 4.5 0 0 0 6.36 6.36l1.6-1.6" />
    </template>
    <template v-else-if="name === 'bookmark'">
      <path d="M6.5 3.5h11a1 1 0 0 1 1 1V21l-6.5-4-6.5 4V4.5a1 1 0 0 1 1-1Z" />
    </template>
    <template v-else-if="name === 'bell'">
      <path d="M18 9a6 6 0 1 0-12 0c0 6-2.5 7-2.5 7h17S18 15 18 9Z" />
      <path d="M10 20a2.2 2.2 0 0 0 4 0" />
    </template>
    <template v-else-if="name === 'edit'">
      <path d="M12 20h9" />
      <path d="M16.5 3.8a2.1 2.1 0 0 1 3 3L8 18.3l-4.2 1.2L5 15.3 16.5 3.8Z" />
    </template>
    <template v-else-if="name === 'back'">
      <path d="M19 12H5" />
      <path d="m11 18-6-6 6-6" />
    </template>
    <template v-else-if="name === 'chart-line'">
      <path d="M3.5 20.5h17" />
      <path d="m5 15.5 4.5-5 3.5 3.5L19 7.5" />
      <path d="M15.5 7.5H19V11" />
    </template>
    <template v-else-if="name === 'chart-bar'">
      <path d="M4 20.5h16" />
      <rect x="6.5" y="10" width="3" height="8" rx="0.8" />
      <rect x="11" y="5" width="3" height="13" rx="0.8" />
      <rect x="15.5" y="13.5" width="3" height="5" rx="0.8" />
    </template>
    <template v-else-if="name === 'chart-stackbar'">
      <path d="M4 20.5h16" />
      <rect x="7" y="9" width="3.4" height="11.5" rx="0.6" />
      <rect x="13.6" y="4.5" width="3.4" height="16" rx="0.6" />
      <path d="M7 14.5h3.4M13.6 11H17" />
    </template>
    <template v-else-if="name === 'chart-area'">
      <path d="M3.5 20.5h17" />
      <path d="M4.5 18.5 9.5 10l4 4.5 6-8.5v12.5h-15Z" />
    </template>
    <template v-else-if="name === 'chart-pie'">
      <path d="M21.2 15.2A9.5 9.5 0 1 1 8.8 2.8" />
      <path d="M21.5 12A9.5 9.5 0 0 0 12 2.5V12h9.5Z" />
    </template>
    <template v-else-if="name === 'chart-rose'">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 3.5v8.5M12 12l6-6M12 12l6 6M12 12v8.5M12 12l-6 6M12 12l-6-6" />
    </template>
    <template v-else-if="name === 'chart-radar'">
      <polygon points="12 3.5 19.5 9.2 16.7 18.8 7.3 18.8 4.5 9.2" />
      <polygon points="12 8 15.6 10.3 14.3 14.8 9.7 14.8 8.4 10.3" />
      <path d="M12 3.5V8M19.5 9.2l-3.9 1.1M16.7 18.8l-2.4-4M7.3 18.8l2.4-4M4.5 9.2l3.9 1.1" />
    </template>
    <template v-else-if="name === 'chart-scatter'">
      <path d="M3.5 20.5h17" />
      <circle cx="7" cy="16.5" r="1.5" />
      <circle cx="10.5" cy="9.5" r="1.5" />
      <circle cx="14.5" cy="14" r="1.5" />
      <circle cx="17.5" cy="7" r="1.5" />
      <circle cx="19" cy="17.5" r="1.5" />
    </template>
    <template v-else-if="name === 'chart-bubble'">
      <circle cx="7.5" cy="15.5" r="3" />
      <circle cx="15" cy="9" r="4.5" />
      <circle cx="17.5" cy="17.5" r="2" />
    </template>
    <template v-else-if="name === 'chart-funnel'">
      <path d="M3.5 4.5h17L14.5 13v6.5l-5 2v-8.5L3.5 4.5Z" />
    </template>
    <template v-else-if="name === 'gauge'">
      <path d="M4.5 17.5a8.5 8.5 0 1 1 15 0" />
      <path d="m12 14 4-5" />
      <circle cx="12" cy="14.5" r="1.2" />
    </template>
    <template v-else-if="name === 'calendar'">
      <rect x="3.5" y="5" width="17" height="16" rx="2" />
      <path d="M8 3v4M16 3v4M3.5 10.5h17" />
    </template>
    <template v-else-if="name === 'sankey'">
      <path d="M3 6h4c8 0 6 6 14 6" />
      <path d="M3 12h2c9 0 7 7 16 7" />
      <path d="M3 6v6" />
    </template>
    <template v-else-if="name === 'sunburst'">
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2.5V9M12 15v6.5M2.5 12H9M15 12h6.5" />
      <path d="m5 5 4.6 4.6M19 19l-4.6-4.6M19 5l-4.6 4.6M5 19l4.6-4.6" />
    </template>
    <template v-else-if="name === 'treemap'">
      <rect x="3.5" y="4" width="17" height="16" rx="1.5" />
      <path d="M12 4v16M3.5 12H12M12 9.5h8.5M16.2 9.5V20" />
    </template>
    <template v-else-if="name === 'wordcloud'">
      <path d="M7 18.5a4.5 4.5 0 0 1-.9-8.9 6 6 0 0 1 11.6-1.6A4.8 4.8 0 0 1 18 18.5H7Z" />
    </template>
    <template v-else-if="name === 'rank'">
      <circle cx="12" cy="14.5" r="4.5" />
      <path d="m8.6 10.9-3.1-7.4h5L12 7l1.5-3.5h5l-3.1 7.4" />
    </template>
    <template v-else-if="name === 'kpi'">
      <circle cx="12" cy="12" r="8.5" />
      <circle cx="12" cy="12" r="4.5" />
      <circle cx="12" cy="12" r="1.1" fill="currentColor" stroke="none" />
    </template>
    <template v-else-if="name === 'table'">
      <rect x="3.5" y="4.5" width="17" height="15" rx="1.5" />
      <path d="M3.5 9.5h17M3.5 14.5h17M9.5 4.5v15M15.5 4.5v15" />
    </template>
    <template v-else-if="name === 'text'">
      <path d="M4.5 6h15M4.5 10.5h15M4.5 15h15M4.5 19.5h9" />
    </template>
    <template v-else-if="name === 'tag'">
      <path d="m3.5 3.5 7 .2a2 2 0 0 1 1.4.6l8 8a2 2 0 0 1 0 2.8l-4.8 4.8a2 2 0 0 1-2.8 0l-8-8a2 2 0 0 1-.6-1.4l-.2-7a1 1 0 0 1 1-1Z" />
      <circle cx="8" cy="8" r="1.3" />
    </template>
    <template v-else-if="name === 'mail'">
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <path d="m4 7.5 8 6 8-6" />
    </template>
    <template v-else-if="name === 'robot'">
      <rect x="5" y="8" width="14" height="10.5" rx="2.5" />
      <path d="M12 8V5" />
      <circle cx="12" cy="3.8" r="1" />
      <circle cx="9.2" cy="12.6" r="1" fill="currentColor" stroke="none" />
      <circle cx="14.8" cy="12.6" r="1" fill="currentColor" stroke="none" />
      <path d="M9.5 15.6h5" />
      <path d="M2.5 11.5v4M21.5 11.5v4" />
    </template>
    <template v-else-if="name === 'feather'">
      <path d="M20.2 12.2a6 6 0 0 0-8.4-8.5L5 10.5V19h8.5l6.7-6.8Z" />
      <path d="m16 8-9.5 9.5" />
      <path d="M17.5 15H9" />
    </template>
    <template v-else-if="name === 'sun'">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5V5M12 19v2.5M2.5 12H5M19 12h2.5M5 5l1.8 1.8M17.2 17.2 19 19M19 5l-1.8 1.8M6.8 17.2 5 19" />
    </template>
    <template v-else-if="name === 'moon'">
      <path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11Z" />
    </template>
    <template v-else-if="name === 'monitor'">
      <rect x="3" y="4" width="18" height="12.5" rx="2" />
      <path d="M9 20.5h6M12 16.5v4" />
    </template>
    <template v-else-if="name === 'cpu'">
      <rect x="6" y="6" width="12" height="12" rx="2" />
      <rect x="10" y="10" width="4" height="4" />
      <path d="M9 2.5V6M15 2.5V6M9 18v3.5M15 18v3.5M2.5 9H6M2.5 15H6M18 9h3.5M18 15h3.5" />
    </template>
    <template v-else-if="name === 'plug'">
      <path d="M9 7V3M15 7V3" />
      <path d="M7 7h10v4.5a5 5 0 0 1-10 0V7Z" />
      <path d="M12 16.5V21" />
    </template>
    <template v-else-if="name === 'menu'">
      <rect x="3.5" y="4" width="17" height="16" rx="2" />
      <path d="M9.5 4v16" />
    </template>
    <template v-else-if="name === 'shield'">
      <path d="M12 2.5 20 6v6c0 5-3.5 8.5-8 9.5C7.5 20.5 4 17 4 12V6l8-3.5Z" />
      <path d="m9 12 2 2 4-4" />
    </template>
    <template v-else-if="name === 'clock'">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7v5l3.5 2" />
    </template>
    <template v-else-if="name === 'wrench'">
      <path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3.5 17.5a2.1 2.1 0 0 0 3 3l5.2-5.2a4.5 4.5 0 0 0 6-6l-2.8 2.8-2.6-.7-.7-2.6 2.8-2.8Z" />
    </template>
    <template v-else-if="name === 'doc'">
      <path d="M14 3H7a1.5 1.5 0 0 0-1.5 1.5v15A1.5 1.5 0 0 0 7 21h10a1.5 1.5 0 0 0 1.5-1.5V7.5L14 3Z" />
      <path d="M14 3v4.5h4.5" />
    </template>
    <template v-else-if="name === 'copy'">
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15h-.5A1.5 1.5 0 0 1 3 13.5v-9A1.5 1.5 0 0 1 4.5 3h9A1.5 1.5 0 0 1 15 4.5V5" />
    </template>
    <template v-else-if="name === 'trash'">
      <path d="M4 6.5h16M9.5 6V4a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v2.5M6.5 6.5 7.3 20a1 1 0 0 0 1 .9h7.4a1 1 0 0 0 1-.9l.8-13.5" />
      <path d="M10 10.5v6M14 10.5v6" />
    </template>
    <template v-else-if="name === 'refresh'">
      <path d="M20.5 12a8.5 8.5 0 1 1-2.6-6.1" />
      <path d="M20.5 3.5v4.4h-4.4" />
    </template>
    <template v-else-if="name === 'close'">
      <path d="m6 6 12 12M18 6 6 18" />
    </template>
    <template v-else-if="name === 'warning'">
      <path d="M12 3.5 22 20H2L12 3.5Z" />
      <path d="M12 9.5V14M12 16.8v.4" />
    </template>
    <template v-else-if="name === 'alert-circle'">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V13M12 15.8v.4" />
    </template>
    <template v-else-if="name === 'info'">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 11v5M12 7.8v.4" />
    </template>
    <template v-else-if="name === 'bulb'">
      <path d="M9 18h6M10 21h4" />
      <path d="M12 3a6 6 0 0 0-3.5 10.9c.8.6 1 1.3 1 2.1h5c0-.8.2-1.5 1-2.1A6 6 0 0 0 12 3Z" />
    </template>
    <template v-else-if="name === 'search'">
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16 16 5 5" />
    </template>
    <template v-else-if="name === 'chat'">
      <path d="M20 4H4a1.5 1.5 0 0 0-1.5 1.5v10A1.5 1.5 0 0 0 4 17h4v4l5-4h7a1.5 1.5 0 0 0 1.5-1.5v-10A1.5 1.5 0 0 0 20 4Z" />
    </template>
    <template v-else-if="name === 'palette'">
      <path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-.9 2-1.8 0-.8-.6-1.2-.6-2.2 0-1 .8-1.8 2-1.8H17a4.5 4.5 0 0 0 4.5-4.5C21.5 6.3 17.2 3 12 3Z" />
      <circle cx="7.5" cy="11" r="1" fill="currentColor" stroke="none" />
      <circle cx="10.5" cy="7" r="1" fill="currentColor" stroke="none" />
      <circle cx="15" cy="7.5" r="1" fill="currentColor" stroke="none" />
    </template>
    <template v-else-if="name === 'contrast'">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 3.5a8.5 8.5 0 0 0 0 17V3.5Z" fill="currentColor" stroke="none" />
    </template>
    <template v-else>
      <rect x="4" y="4" width="16" height="16" rx="3" />
      <path d="M9 12h6" />
    </template>
  </svg>
</template>

<script setup>
defineProps({
  name: { type: String, default: '' },
  size: { type: [Number, String], default: 18 },
  stroke: { type: [Number, String], default: 1.7 },
})
</script>
