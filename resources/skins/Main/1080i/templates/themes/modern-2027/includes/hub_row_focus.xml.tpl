<!-- Focus pinned to the row's first slot, the row scrolling under it - the same as
     Recommended's hub rows (script-plex-recommended.xml.tpl, which explains the tail).
     movement = itemsPerPage - 1, itemsPerPage being ({{ w }} - {{ slot }}) / {{ slot }} + 1 = {{ per }}: the last
     items spread to the last whole slot, where this row, a plain list before, left them. -->
<focusposition>0</focusposition>
<movement>{{ per - 1 }}</movement>
<preloaditems>4</preloaditems>
