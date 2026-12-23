{#- The Extras row's cards (item and focused layouts), shared by Pre-play, Seasons and Episodes. Params: screen ("pre_play", "seasons" or "episodes"; picks the notes and the card's second line) and list_id (the list's id). -#}
<!-- ITEM LAYOUT ########################################## -->
{% if screen == "seasons" %}
<!-- Art 299x168 -> 512x288, rounded-corner ar16x9 mask, duration badge, ring-mask focus
     indicator - matches Pre-play's own extras row exactly (script-plex-pre_play.xml.tpl)
     on request; only the outer positioning (posx=5, the resting x=115 baseline the rest
     of this screen's rows share) stays this screen's own, not Pre-play's. Cell width 544,
     matching Pre-play's own value exactly (not the old extras row's 60px margin, which
     was an outlier - this screen's other three rows all use a ~30-32px margin, and 512 +
     that lands on the same 544 Pre-play already uses). Second line below the title is
     the extra type (e.g. "Trailer"), back on request - Pre-play doesn't have one, relying
     on the duration badge instead. -->
{% elif screen == "episodes" %}
<!-- Art 299x168 -> 512x288, rounded-corner ar16x9 mask, duration badge, ring-mask focus
     indicator, second line below the title for the extra type - matches Seasons' own
     Extras row exactly (itself matching Pre-play's, script-plex-pre_play.xml.tpl). Cell
     width 544, matching Seasons'/Pre-play's own value. -->
{% endif %}
<itemlayout width="544">
    <control type="group">
{% if screen == "pre_play" %}<!-- 5, back to the old value - see the Roles row's own comment above. -->{% endif %}
        <posx>5</posx>
        <posy>{{ vscale(61) }}</posy>
        <!-- Resting shadow, ungated: matches the poster rows, the home hubs and every library
             grid, where an unfocused card still sits on its own shadow. The focusedlayout draws
             the same box gated on Control.HasFocus, so the focused card keeps its own. -->
        {% include "includes/ar16x9_card_shadow.xml.tpl" %}
        <control type="group">
            <posx>3</posx>
            <posy>{{ vscale(3) }}</posy>
            <!-- The placeholder card, under the art while it loads (see hub_itemlayout_poster.xml.tpl) -->
{% if screen == "pre_play" %}            {% include "includes/ar16x9_card_art.xml.tpl" with art_note=True %}{% else %}            {% include "includes/ar16x9_card_art.xml.tpl" %}{% endif %}
            <control type="group">
                <posx>0</posx>
                <posy>0</posy>
                <width>512</width>
                <height>{{ vscale(288) }}</height>
                <control type="image">
                    <right>10</right>
                    <bottom>{{ vscale(10) }}</bottom>
                    <width>64</width>
                    <height>{{ vscale(26) }}</height>
                    <texture>script.plex/white-square-rounded.png</texture>
                    <colordiffuse>99000000</colordiffuse>
                </control>
                <control type="label">
                    <animation effect="zoom" start="60" end="60" time="0" reversible="false" center="auto" condition="true">Conditional</animation>
                    <right>42</right>
                    <bottom>{{ vscale(10) }}</bottom>
                    <width>auto</width>
                    <height>{{ vscale(26) }}</height>
                    <font>font32</font>
                    <align>center</align>
                    <aligny>center</aligny>
                    <textcolor>FFEEEEEE</textcolor>
                    <label>$INFO[ListItem.Property(extra.duration)]</label>
                </control>
            </control>
            <control type="textbox">
                <posx>0</posx>
                <posy>{{ vscale(297) }}</posy>
                <width>512</width>
                {% if screen == "pre_play" %}<height>{{ vscale(60) }}</height>{% else %}<height>{{ vscale(30) }}</height>{% endif %}
                <font>font10</font>
                <align>center</align>
                <textcolor>FFFFFFFF</textcolor>
                <label>$INFO[ListItem.Label]</label>
            </control>
{% if screen == "pre_play" %}
    {% include "includes/card_boundary.xml.tpl" %}
{% else %}
{% if screen == "seasons" %}
            <!-- Extra type (e.g. "Trailer") - back on request, same style as Roles' own
                 second line (font10, AAFFFFFF). Title textbox above shrunk from 60 to 30
                 (one line) so this sits right under the actual text instead of a top-
                 aligned box's own dead space below a short title. -->
{% endif %}
            <control type="label">
                <scroll>false</scroll>
                <posx>0</posx>
                <posy>{{ vscale(327) }}</posy>
                <width>512</width>
                <height>{{ vscale(30) }}</height>
                <font>font10</font>
                <align>center</align>
                <textcolor>AAFFFFFF</textcolor>
                <label>$INFO[ListItem.Label2]</label>
            </control>
{% endif %}
        </control>
    </control>
</itemlayout>

<!-- FOCUSED LAYOUT ####################################### -->
<focusedlayout width="544">
    <control type="group">
        <posx>5</posx>
        <posy>{{ vscale(61) }}</posy>
        <control type="group">
            <animation effect="zoom" start="100" end="104" time="100" center="3,{{ vscale(147) }}" reversible="false">Focus</animation>
            <animation effect="zoom" start="104" end="100" time="100" center="3,{{ vscale(147) }}" reversible="false">UnFocus</animation>
            <posx>0</posx>
            <posy>0</posy>
            <control type="image">
                <!-- Ungated, unlike the focus ring below it: f10d4074 established that
                     gating a card's drop shadow on Control.HasFocus makes the selected
                     card the only one on screen without a shadow the moment focus leaves
                     the list for the button row, sidebar or scrubber - and the shadow
                     visibly pops back in as Kodi settles the layout. The itemlayout draws
                     this same box unconditionally, so this one matches it. -->
                <posx>0</posx>
                <posy>0</posy>
                <width>536</width>
                <height>{{ vscale(312) }}</height>
                <texture border="24" infill="false">script.plex/drop-shadow-directional.png</texture>
            </control>
            <control type="group">
                <posx>3</posx>
                <posy>{{ vscale(3) }}</posy>
                <!-- The placeholder card, under the art while it loads (see hub_itemlayout_poster.xml.tpl) -->
                {% include "includes/ar16x9_card_art.xml.tpl" %}
                <control type="group">
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>512</width>
                    <height>{{ vscale(288) }}</height>
                    <control type="image">
                        <right>10</right>
                        <bottom>{{ vscale(10) }}</bottom>
                        <width>64</width>
                        <height>{{ vscale(26) }}</height>
                        <texture>script.plex/white-square-rounded.png</texture>
                        <colordiffuse>99000000</colordiffuse>
                    </control>
                    <control type="label">
                        <animation effect="zoom" start="60" end="60" time="0" reversible="false" center="auto" condition="true">Conditional</animation>
                        <right>42</right>
                        <bottom>{{ vscale(10) }}</bottom>
                        <width>auto</width>
                        <height>{{ vscale(26) }}</height>
                        <font>font32</font>
                        <align>center</align>
                        <aligny>center</aligny>
                        <textcolor>FFEEEEEE</textcolor>
                        <label>$INFO[ListItem.Property(extra.duration)]</label>
                    </control>
                </control>
                <control type="textbox">
                    <posx>0</posx>
                    <posy>{{ vscale(297) }}</posy>
                    <width>512</width>
                    {% if screen == "pre_play" %}<height>{{ vscale(60) }}</height>{% else %}<height>{{ vscale(30) }}</height>{% endif %}
                    <font>font10</font>
                    <align>center</align>
                    <textcolor>FFFFFFFF</textcolor>
                    <label>$INFO[ListItem.Label]</label>
                </control>
{% if screen != "pre_play" %}
                <control type="label">
                    <scroll>Control.HasFocus({{ list_id }})</scroll>
                    <posx>0</posx>
                    <posy>{{ vscale(327) }}</posy>
                    <width>512</width>
                    <height>{{ vscale(30) }}</height>
                    <font>font10</font>
                    <align>center</align>
                    <textcolor>AAFFFFFF</textcolor>
                    <label>$INFO[ListItem.Label2]</label>
                </control>
{% endif %}
            </control>
{% if screen == "seasons" %}
            <!-- Ring-mask focus indicator, not the old bordered selected.png overlay -
                 matches Pre-play's own extras row exactly: ring-mask-ar16x9.png diffused
                 over white-square.png, tinted FFE9A20D, plain-stretched with no border,
                 3px overflow past the art on every side. -->
{% elif screen == "episodes" %}
            <!-- Ring-mask focus indicator, not the old bordered selected.png overlay -
                 matches Seasons'/Pre-play's own Extras row exactly. -->
{% else %}
            <!-- Ring-mask focus indicator, not the old bordered selected.png overlay -
                 matches how ar16x9 art actually does this on the episode screens
                 (script-plex-episodes.xml.tpl): same ring-mask-ar16x9.png diffused over
                 white-square.png, tinted FFE9A20D, plain-stretched with no border, and
                 the same 3px overflow past the art on every side (episodes.xml.tpl uses
                 5,5.5->445,250 art against a 0,0.5->451,255.5 ring - a 3px gap; this art
                 sits at 5,5, so posx/posy=2 gives the same 3px gap here). Not identical
                 in one respect: this art (512x288) is much closer to the mask's own
                 native 781x440 resolution than episodes' 445x250 thumbs are, so the same
                 asset's fixed-width line renders visibly thicker here even at a matching
                 3px gap - a real limitation of a raster mask with no border-slice
                 equivalent (see the reviews card's own comments on why border+diffuse
                 isn't a working combination in this codebase). -->
{% endif %}
            <control type="image">
                <visible>Control.HasFocus({{ list_id }})</visible>
                <posx>3</posx>
                <posy>0</posy>
                <width>512</width>
                <height>{{ vscale(294) }}</height>
                <texture>script.plex/masks/ring-mask-ar16x9.png</texture>
                <colordiffuse>FFE9A20D</colordiffuse>
            </control>
        </control>
    </control>
</focusedlayout>
