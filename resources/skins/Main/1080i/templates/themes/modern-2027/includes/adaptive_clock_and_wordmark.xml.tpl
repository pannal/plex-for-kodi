{# A solid background can have any colour. The empty or hidden hero uses the dark panel. #}
{% with art_visible = "String.IsEmpty(Window.Property(use_solid_background)) + !String.IsEmpty(Window.Property(dynamic_backgrounds)) + !String.IsEmpty(Window.Property(background)) + String.IsEmpty(Window.Property(hero.no_art)) + String.IsEmpty(Window.Property(no_hero_art))" %}
<control type="image">
    <visible>{{ art_visible }} + !String.IsEmpty(Window.Property(header.tint))</visible>
    <right>0</right><top>0</top><width>520</width><height>{{ vscale(190) }}</height>
    {# Hold the outgoing texture until the bright frame has begun to recede. #}
    <animation effect="fade" start="100" end="0" delay="100" time="175">Hidden</animation>
    <animation effect="fade" start="0" end="100" time="120">Visible</animation>
    <fadetime>250</fadetime>
    <texture>script.plex/modern-2027/masks/header-tints/t$INFO[Window.Property(header.tint.texture)].png</texture>
</control>
{% for dx, dy, ink in ((-1, 0, 'edge'), (1, 0, 'edge'), (0, -1, 'edge'), (0, 1, 'edge'), (0, 0, 'black'), (0, 0, 'white')) %}
<control type="label"{% if ink == 'black' %} id="9221"{% elif ink == 'edge' and dx == -1 %} id="9222"{% endif %}>
    {% if ink == 'edge' %}
    <visible>!String.IsEmpty(Window.Property(use_solid_background)) + String.IsEmpty(Window.Property(clock.solid_ink))</visible>
    {% elif ink == 'black' %}
    <visible>[{{ art_visible }} + String.IsEqual(Window.Property(clock.ink),black)] | String.IsEqual(Window.Property(clock.solid_ink),black)</visible>
    {% else %}
    <visible>![{{ art_visible }} + String.IsEqual(Window.Property(clock.ink),black)] + !String.IsEqual(Window.Property(clock.solid_ink),black)</visible>
    {% endif %}
    {% if ink != 'edge' %}<animation effect="fade" start="0" end="100" time="140" reversible="true">VisibleChange</animation>{% endif %}
    {% include "includes/clock_fields.xml.tpl" %}
    <textcolor>{% if ink == 'white' %}FFFFFFFF{% else %}FF000000{% endif %}</textcolor>
</control>
{% endfor %}
{% for provider in ('plex', 'jellyfin', 'silo') %}
<control type="image">
    <visible>[[{{ art_visible }} + String.IsEqual(Window.Property(wordmark.ink),black)] | String.IsEqual(Window.Property(clock.solid_ink),black)] + String.IsEqual(Window(10000).Property(script.plex.server_type),{{ provider }})</visible>
    <animation effect="fade" start="0" end="100" time="140" reversible="true">VisibleChange</animation>
    <posx>153r</posx><posy>{{ vscale(42) }}</posy>
    <width>93</width><height>{{ vscale(43) }}</height>
    <aspectratio scalediffuse="true">keep</aspectratio>
    <texture diffuse="script.plex/modern-2027/masks/{{ provider }}-wordmark.png">script.plex/home/$INFO[Window(10000).Property(script.plex.server_type)].png</texture>
</control>
{% endfor %}
{% for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (0, 0)) %}
<control type="image">
    {% if dx or dy %}
    <visible>Control.IsVisible(9222)</visible>
    <colordiffuse>FF000000</colordiffuse>
    {% else %}
    <animation effect="fade" start="0" end="100" time="140" reversible="true">VisibleChange</animation>
    <visible>![[{{ art_visible }} + String.IsEqual(Window.Property(wordmark.ink),black)] | String.IsEqual(Window.Property(clock.solid_ink),black)]</visible>
    {% endif %}
    <posx>{{ 153 - dx }}r</posx><posy>{{ vscale(42) + dy }}</posy>
    <width>93</width><height>{{ vscale(43) }}</height>
    <aspectratio>keep</aspectratio>
    <texture>script.plex/home/$INFO[Window(10000).Property(script.plex.server_type)].png</texture>
</control>
{% endfor %}
{% endwith %}
