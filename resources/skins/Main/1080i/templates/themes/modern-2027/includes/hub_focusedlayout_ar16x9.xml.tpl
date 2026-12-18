<!-- 16x9 focused layout (512x288) - uses hub_id variable. Same card recipe as
     hub_itemlayout_ar16x9.xml.tpl (see its own header comment), plus the episode screen's focus
     treatment (script-plex-episodes.xml.tpl's focusedlayout): 104% zoom about the art's own
     centre and a 518x294 ring-mask-ar16x9.png ring (art + the 6px ring-to-image margin the whole
     card recipe uses) tinted FFE9A20D - not the old 110% zoom / home/selected.png 9-slice border.
     The ring is still gated on Control.HasFocus (this layout renders for the selected item of
     every row, focused or not - only the focused row should show a ring). The shadow is not
     gated, matching the episode screen and the square hub tiles. -->
<focusedlayout width="544" condition="String.IsEqual(Window.Property(hub.display.{{ hub_id }}),ar16x9)">
    <control type="group">
        <!-- 5, not 55: compensates for the parent grouplist's posx moving from 55 to 105
             (see script-plex-recommended.xml.tpl) so this item's resting position is unchanged. -->
        <posx>5</posx>
        <!-- Always top-anchored - see hub_itemlayout_poster.xml.tpl's own matching comment. -->
        <posy>{{ vscale(52) }}</posy>
        <control type="group">
            <visible>String.IsEmpty(ListItem.Property(is.end)) | !String.IsEmpty(ListItem.Property(is.placeholder))</visible>
            <!-- 259,147 = the art's centre in this group's own frame (3 inset + 512/2, 3 + 288/2)
                 - the episode screen's own zoom centre. -->
            <animation effect="zoom" start="100" end="104" time="100" center="259,{{ vscale(147) }}" reversible="false">Focus</animation>
            <animation effect="zoom" start="104" end="100" time="100" center="259,{{ vscale(147) }}" reversible="false">UnFocus</animation>
            <posx>0</posx>
            <posy>0</posy>
            {% include "includes/ar16x9_card_shadow.xml.tpl" %}
            <control type="group">
                <posx>3</posx>
                <posy>3</posy>
                <control type="image">
                    <!-- See hub_itemlayout_ar16x9.xml.tpl's own copy of this control for the full
                         reasoning. -->
                    <visible>!String.IsEmpty(ListItem.Property(is.photo))</visible>
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>512</width>
                    <height>{{ vscale(288) }}</height>
                    <texture>script.plex/masks/ar16x9-mask.png</texture>
                    <colordiffuse>FF191B1E</colordiffuse>
                </control>
                <!-- The placeholder card, under the art while it loads (see hub_itemlayout_poster.xml.tpl) -->
                <control type="image">
                    <visible>String.IsEmpty(ListItem.Property(is.photo))</visible>
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>512</width>
                    <height>{{ vscale(288) }}</height>
                    <texture>script.plex/masks/ar16x9-mask.png</texture>
                    <colordiffuse>0AFFFFFF</colordiffuse>
                </control>
                <control type="image">
                    <!-- fallback=: no URL yet or failed - see hub_itemlayout_ar16x9.xml.tpl's own copy. -->
                    <visible>String.IsEmpty(ListItem.Property(is.photo))</visible>
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>512</width>
                    <height>{{ vscale(288) }}</height>
                    <texture background="true" diffuse="script.plex/masks/ar16x9-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
                    <aspectratio scalediffuse="false">scale</aspectratio>
                </control>
                <control type="image">
                    <visible>!String.IsEmpty(ListItem.Property(is.photo))</visible>
                    <posx>0</posx>
                    <posy>0</posy>
                    <width>512</width>
                    <height>{{ vscale(288) }}</height>
                    <texture background="true" diffuse="script.plex/masks/ar16x9-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
                    <aspectratio scalediffuse="false">keep</aspectratio>
                </control>
                {% include "includes/card_progress_bar.xml.tpl" with x=8 & y=280 & w=496 & h=5 & mask="progress-bar-mask-496.png" %}
                <!-- Episode-number badge + watched indicator - see hub_itemlayout_ar16x9.xml.tpl's
                     own copies. -->
                {% include "includes/hub_episode_badge.xml.tpl" %}
                <control type="group">
                    <visible>!String.IsEmpty(ListItem.Property(episode.number))</visible>
                    {% include "includes/watched_indicator.xml.tpl" with xoff=472 & uw_size=35 & wbg_w=40 & wbg="script.plex/masks/badge-mask-bl-only.png" %}
                </control>
                <control type="group">
                    <visible>String.IsEmpty(ListItem.Property(episode.number))</visible>
                    {% include "includes/watched_indicator.xml.tpl" with xoff=512 & uw_size=35 & wbg_w=40 %}
                </control>
            </control>
            <control type="image">
                <visible>Control.HasFocus({{ hub_id }})</visible>
                <posx>0</posx>
                <posy>0.5</posy>
                <width>518</width>
                <height>{{ vscale(294) }}</height>
                <texture>script.plex/masks/ring-mask-ar16x9.png</texture>
                <colordiffuse>FFE9A20D</colordiffuse>
            </control>
        </control>
    </control>
</focusedlayout>