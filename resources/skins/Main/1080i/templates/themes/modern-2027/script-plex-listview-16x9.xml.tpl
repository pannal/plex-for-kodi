{% extends "script-plex-listview-square.xml.tpl" %}
{% block listview_art %}
<control type="image">
    <width>630</width>
    <height>{{ vscale(355) }}</height>
    <fadetime>500</fadetime>
    <aspectratio>scale</aspectratio>
    <texture background="true" fallback="script.plex/thumb_fallbacks/movie.png">$INFO[Container(101).ListItem.Property(art)]</texture>
</control>
{% endblock listview_art %}
