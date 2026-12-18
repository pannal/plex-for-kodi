{# The slim menu scrollbar beside a list: a rounded 8 px bar on the strip right of the list, which takes its clicks.
   Parameters: bar_id, visible (Kodi condition, "" for always), x (the list's right edge), area (the strip's width),
   inset (the bar's offset into the strip), height (already scaled), list_id (Left goes back to it). #}
<control type="scrollbar" id="{{ bar_id }}">
    {% if visible %}<visible>{{ visible }}</visible>{% endif %}
    <left>{{ x }}</left>
    <top>0</top>
    <width>{{ area }}</width>
    <height>{{ height }}</height>
    {% include "includes/scrollbar_style.xml.tpl" with bar=8 & inset=inset & cap=4 & track="30000000" & color="66FFFFFF" & focus="DDFFFFFF" %}
    <onleft>{{ list_id }}</onleft>
</control>
