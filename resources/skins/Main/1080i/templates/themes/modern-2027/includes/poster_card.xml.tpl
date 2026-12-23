<control type="image">
    {% if gate %}<visible>{{ gate }}</visible>{% endif %}
    {% if ungated_note %}<!-- Ungated, unlike the focus ring below it: f10d4074 established that
         gating a card's drop shadow on Control.HasFocus makes the selected
         card the only one on screen without a shadow the moment focus leaves
         the list for the button row, sidebar or scrubber - and the shadow
         visibly pops back in as Kodi settles the layout. The itemlayout draws
         this same box unconditionally, so this one matches it. -->{% endif %}
    <posx>0</posx>
    <posy>0</posy>
    <width>264</width>
    <height>{{ vscale(384) }}</height>
    <texture border="24" infill="false">script.plex/drop-shadow-directional.png</texture>
</control>
<control type="group">
    {% if gate %}<visible>{{ gate }}</visible>{% endif %}
    <posx>3</posx>
    <posy>{{ vscale(3) }}</posy>
    <!-- The placeholder card, under the art while it loads (see hub_itemlayout_poster.xml.tpl) -->
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>240</width>
        <height>{{ vscale(360) }}</height>
        <texture>script.plex/masks/poster-mask.png</texture>
        <colordiffuse>0AFFFFFF</colordiffuse>
    </control>
    <control type="image">
        {% if art_note %}<!-- See hub_itemlayout_poster.xml.tpl's own copy of this control for the full
             reasoning (native fallback=, not a separate stacked/masked control). -->{% endif %}
        <posx>0</posx>
        <posy>0</posy>
        <width>240</width>
        <height>{{ vscale(360) }}</height>
        <texture background="true" diffuse="script.plex/masks/poster-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
        <aspectratio scalediffuse="false">scale</aspectratio>
    </control>
    {% if not no_progress %}{% include "includes/card_progress_bar.xml.tpl" with x=8 & y=352 & w=224 & h=5 & mask="progress-bar-mask-224.png" & note=progress_note %}{% endif %}
    {% include "includes/watched_indicator.xml.tpl" with xoff=240 & uw_size=48 & wbg_w=34.4 & wbg_h=34.4 & with_count=True & scale="medium" %}
    {% if captions %}{% include captions %}{% endif %}
</control>
