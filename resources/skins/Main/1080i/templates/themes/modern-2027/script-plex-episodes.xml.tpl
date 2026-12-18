{% extends "default.xml.tpl" %}
{# Slots the persistent sidebar rail in at the header's left - see
   script-plex-pre_play.xml.tpl's identical opt-in and the comment there
   explaining why the rail must be appended after super()'s header output rather than filled
   into default.xml.tpl's header_sidebar block (that block sits inside header group 200, which
   slides off-screen on scroll). The rail's server/user buttons are ids 201/202, handled with
   the section list below. #}
{% block backgroundcolor %}<backgroundcolor>0xff111111</backgroundcolor>{% endblock %}
{% block header_clock %}{% include "includes/adaptive_clock_and_wordmark.xml.tpl" %}{% endblock %}
{% block header %}
    {% with rail_header = True %}{{ super() }}{% endwith %}
    {% include "includes/sidebar.xml.tpl" %}
{% endblock header %}
{% block content %}
<control type="group" id="50">
    <!-- -179, not -125: the base offset for the hub-row ladder, so every hub heading box lands on
         y=301 like Seasons/Pre-play/Artist. Tuned here rather than in the tier below because that
         tier's -540 is mirrored in Python (EpisodesWindow.getRoleItemDDPosition(), episodes.py) and
         changing it would desync the drag-drop target. -->
    <animation effect="slide" end="0,{{ vscale(-179) }}" time="200" tween="quadratic" easing="out" condition="!String.IsEmpty(Window.Property(on.extras))">Conditional</animation>
    <!-- Slide right while the sidebar rail is expanded (focused), matching Home/Library/Pre-play -->
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),0) + Control.IsVisible(500)" reversible="true">
        <!-- -540, not -500: grown by the same 40px the episode row + button row wrapper grew when the
             episode thumbnails were resized to match Extras' own art size (445x250 -> 512x288) - see the
             wrapping group's own "492 = 347 + 145" comment below for the full math. Mirrored in Python
             (EpisodesWindow.getRoleItemDDPosition(), episodes.py) since that drag-drop position math
             reads this same slide amount. -->
        <effect type="slide" end="0,{{ vscale(-540) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),2) + Control.IsVisible(502)" reversible="true">
        <!-- -410 = Roles' own footprint (405 + grouplist 60's itemgap 5). Gated on group 502 (Roles), so
             with no cast data it correctly does not fire and Extras still lands on 301. -->
        <effect type="slide" end="0,{{ vscale(-410) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),3) + Control.IsVisible(503)" reversible="true">
        <!-- -458 = Extras' own footprint (453 + grouplist 60's itemgap 5), for Related (404) - a
             skipChildren show's season card only. Gated on group 503 (Extras), same idea as Roles' tier. -->
        <effect type="slide" end="0,{{ vscale(-458) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <ondown condition="!String.IsEmpty(Window.Property(disable_playback))">400</ondown>

    <!-- posx=60, not 0: clears the collapsed sidebar rail's icon column, matching the same
         resting-position shift pre_play/Library made when they adopted the rail. Every child
         below is positioned relative to this group, so the shift applies uniformly without
         touching any of their own pixel-tuned offsets. -->
    <posx>60</posx>
    <!-- 145, not the long-standing 155: dropped 10 with the header (135 -> 125, 2026-09-20) so the
         clearlogo box lands at the same absolute y=125 as Pre-play/Seasons/Home's hero overlay -
         every child is relative to this group, so the carousel/buttons/Roles/Extras below all
         moved up 10 with it, the same shift every other screen's content took. Absolute y figures
         quoted in comments further down that were derived from 155 are all 10 less now. -->
    <posy>{{ vscale(145) }}</posy>
    <!--<defaultcontrol>101</defaultcontrol>-->

    <control type="group">
        <posx>0</posx>
        <posy>0</posy>
        <width>1920</width>
        <height>{{ vscale(600) }}</height>
        <!-- The show title and clearLogo use their usual header slots below the season tabs. -->
        <control type="label">
            <visible>String.IsEmpty(Window.Property(clear.logo))</visible>
            <posx>53</posx>
            <posy>{{ vscale(28) }}</posy>
            <width>660</width>
            <height>{{ vscale(61) }}</height>
            <font>font45_title</font>
            <align>left</align>
            <aligny>bottom</aligny>
            <scroll>true</scroll>
            <scrollspeed>35</scrollspeed>
            <textcolor>FFFFFFFF</textcolor>
            <label>$INFO[Container(400).ListItem.Property(show.title)]</label>
        </control>
        <control type="image">
            <visible>!String.IsEmpty(Window.Property(clear.logo))</visible>
            <posx>53</posx>
            <posy>{{ vscale(-20) }}</posy>
            <width>660</width>
            <height>{{ vscale(98) }}</height>
            <aspectratio align="left" aligny="bottom">keep</aspectratio>
            <texture background="true">$INFO[Window.Property(clear.logo)]</texture>
        </control>
        <!-- Use the Home hero's episode-title width in both logo states. -->
        <control type="label">
            <posx>53</posx>
            <posy>{{ vscale(97) }}</posy>
            <width>1120</width>
            <height>{{ vscale(51) }}</height>
            <font>font32_title</font>
            <align>left</align>
            <aligny>top</aligny>
            <scroll>true</scroll>
            <scrollspeed>35</scrollspeed>
            <textcolor>FFD2CCCE</textcolor>
            <label>$INFO[Container(400).ListItem.Property(title)]</label>
        </control>

        <!-- Metadata row: matches Recommended's/Pre-play's own includes/pp_meta_row.xml.tpl (font20, each
             field its own label 23px apart via an inner grouplist, the time-left pill 23px after them,
             30-tall white-square-rounded pills with textoffsetx 10 - see that file for why; restyled to
             match it on request, 2026-10-01) - not included directly since that file reads
             Window.Property, and this row needs to track whichever episode is currently focused in the
             carousel instead (Container(400).ListItem.Property). No episode code here - this screen
             shows it elsewhere. Genre sits between date and content rating, formatted the same way
             Pre-play's own genres.short is (first 2 genres, comma-joined - see
             EpisodesWindow.updateProperties()/setItemInfo(), episodes.py). -->
        <!-- Unavailable replaces the row, as in includes/pp_meta_row.xml.tpl (see there). -->
        <control type="grouplist">
            <posx>53</posx>
            <posy>{{ vscale(155) }}</posy>
            <!-- 900, as includes/pp_meta_row.xml.tpl's -->
            <width>900</width>
            <height>{{ vscale(32) }}</height>
            <align>left</align>
            <itemgap>0</itemgap>
            <orientation>horizontal</orientation>
            <usecontrolcoords>true</usecontrolcoords>
            <control type="grouplist">
                <width>900</width>
                <height>{{ vscale(32) }}</height>
                <itemgap>23</itemgap>
                <orientation>horizontal</orientation>
                <usecontrolcoords>true</usecontrolcoords>
                {% for prop in ('duration', 'date', 'genres.short') %}
                <control type="label">
                    <visible>String.IsEmpty(Container(400).ListItem.Property(unavailable)) + !String.IsEmpty(Container(400).ListItem.Property({{ prop }}))</visible>
                    <width>auto</width>
                    <height>{{ vscale(30) }}</height>
                    <font>font20</font>
                    <align>left</align>
                    <textcolor>FFD2CCCE</textcolor>
                    <shadowcolor>66000000</shadowcolor>
                    <label>$INFO[Container(400).ListItem.Property({{ prop }})]</label>
                </control>
                {% endfor %}
            {% include "includes/classification_badge.xml.tpl" with source="Container(400).ListItem.Property" %}
            </control>
            <!-- the edition pill (includes/pp_meta_row.xml.tpl's): a show's edition, which Plex gives its seasons
                 and episodes too -->
            <control type="button">
                <enable>false</enable>
                <visible>!String.IsEmpty(Container(400).ListItem.Property(edition)) + String.IsEmpty(Container(400).ListItem.Property(unavailable))</visible>
                <posx>23</posx>
                <width>auto</width>
                <height>{{ vscale(30) }}</height>
                <font>font20</font>
                <align>center</align>
                <aligny>top</aligny>
                <focusedcolor>FFD2CCCE</focusedcolor>
                <textcolor>FFD2CCCE</textcolor>
                <disabledcolor>FFD2CCCE</disabledcolor>
                <textoffsetx>10</textoffsetx>
                <texturefocus colordiffuse="40000000" border="8">script.plex/white-square-rounded.png</texturefocus>
                <texturenofocus colordiffuse="40000000" border="8">script.plex/white-square-rounded.png</texturenofocus>
                <label>$INFO[Container(400).ListItem.Property(edition)]</label>
            </control>
            <control type="button">
                <enable>false</enable>
                <visible>!String.IsEmpty(Container(400).ListItem.Property(remainingTime)) + String.IsEmpty(Container(400).ListItem.Property(unavailable))</visible>
                <posx>23</posx>
                <posy>{{ vscale(2) }}</posy>
                <width>auto</width>
                <height>{{ vscale(30) }}</height>
                <font>font20</font>
                <align>center</align>
                <aligny>top</aligny>
                <textoffsety>{{ vscale(-2) }}</textoffsety>
                <focusedcolor>FFE5A00D</focusedcolor>
                <textcolor>FFE5A00D</textcolor>
                <disabledcolor>FFE5A00D</disabledcolor>
                <textoffsetx>10</textoffsetx>
                <texturefocus colordiffuse="40000000" border="8">script.plex/white-square-rounded.png</texturefocus>
                <texturenofocus colordiffuse="40000000" border="8">script.plex/white-square-rounded.png</texturenofocus>
                <label>$INFO[Container(400).ListItem.Property(remainingTime)]</label>
            </control>
            <control type="button">
                <enable>false</enable>
                <visible>!String.IsEmpty(Container(400).ListItem.Property(unavailable))</visible>
                <posx>0</posx>
                <width>auto</width>
                <height>{{ vscale(30) }}</height>
                <font>font20</font>
                <align>center</align>
                <aligny>top</aligny>
                <focusedcolor>FFFFFFFF</focusedcolor>
                <textcolor>FFFFFFFF</textcolor>
                <disabledcolor>FFFFFFFF</disabledcolor>
                <textoffsetx>10</textoffsetx>
                <texturefocus colordiffuse="FFAC3223" border="8">script.plex/white-square-rounded.png</texturefocus>
                <texturenofocus colordiffuse="FFAC3223" border="8">script.plex/white-square-rounded.png</texturenofocus>
                <label>$ADDON[{{ core.addon_id }} 32312]</label>
            </control>
        </control>

        {% include "includes/critic_audience_row.xml.tpl" with source="Container(400).ListItem.Property" & x=53 & y=210 & ratings_id=7850 %}

        <control type="textbox">
            <!-- Balance the synopsis between metadata and streams when the ratings row is empty. -->
            <animation effect="slide" end="0,{{ vscale(-30) }}" time="0" condition="!Control.IsVisible(7850)">Conditional</animation>
            <posx>53</posx>
            <posy>{{ vscale(257) }}</posy>
            <width>813</width>
            <height>{{ vscale(90) }}</height>
            <font>font10</font>
            <align>left</align>
            <textcolor>FFD2CCCE</textcolor>
            <shadowcolor>66000000</shadowcolor>
            <scrolltime>200</scrolltime>
            <autoscroll delay="2000" time="2000" repeat="10000">true</autoscroll>
            <label>$INFO[Container(400).ListItem.Property(summary)]</label>
        </control>
        <!-- Match the movie's stream row at screen x=113, y=510, below the synopsis. -->
        {% include "includes/media_info_pills.xml.tpl" with posx=53 & posy=365 & row_width=1300 & align_left=True & propref="Container(400).ListItem.Property" %}

    </control>

    <!-- EPISODES -->
    <!-- Keep the episode artwork and its actions together below the media info pills. -->
    <control type="group">
        <posx>0</posx>
        <posy>{{ vscale(447) }}</posy>
        <width>1920</width>
        <!-- 452 = 307 (button row's own posy below, see its comment) + 145 (buttons) -->
        <height>{{ vscale(452) }}</height>

        <!-- A fixedlist (see the child control's own comment below for its focusposition) - the
             focused item anchors to the row's first cell instead of moving with the rest of the row.
             500 is a clipping mask (grouplist clips its children, a plain group doesn't); the
             fixedlist inside it fills that mask directly (posx=0, width matching 500's own 1875) - a
             first-cell anchor doesn't need the oversized/negative-shifted box the old dead-center
             version required.
             500's own onup/ondown/onleft/onright are still required here (duplicated onto the child list
             too): a grouplist wrapper doesn't automatically forward its child's direction rules for keys
             outside its own orientation axis - same reason the buttongroup grouplist (300) below
             defines its own onup/ondown rather than relying on its buttons'.

             posx=45, not 0 (width shrunk from 1920 to 1875 to match, keeping the right edge fixed): clip
             edge lands at absolute x=105 (group 50's own posx=60 + this 45), matching Seasons' own clip
             line exactly (see Seasons' list 400's own comment). Also still gives departing thumbnails room
             to clear the collapsed sidebar rail's icon column before this grouplist's own clip boundary
             cuts them off, same rationale as Home's identical fix for its hub posters (script-plex-
             home.xml.tpl's grouplist 50, posx 55->100) - see that file's own comment for the full
             rationale. Kept even though this row is no longer fixed-center: departing items still scroll
             past this same left edge as the list pages, so the same sidebar-icon clearance concern still
             applies.

             onleft: noop while the focused item is the left-pagination boundary marker (Container(400)
             reads off whichever item currently has focus, same pattern the info row above uses) - pressing
             left there must stay put so EpisodesPaginator's boundaryHit check (onAction) fires and loads
             the previous page instead of the rail stealing focus mid-pagination. Once truly at the first
             episode (no boundary marker left to land on), onleft falls through to the sidebar (9000).
             onright stays an unconditional hard stop, same idiom as Roles/Extras/Related/Seasons' own season
             row below - past the last episode there's nothing to page to on the right that would need the
             same escape hatch, and a plain list with no onright would otherwise wrap natively to the first
             item instead of stopping. -->
        <control type="grouplist" id="500">
            <posx>45</posx>
            <posy>0</posy>
            <visible>Integer.IsGreater(Container(400).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <height>{{ vscale(400) }}</height>
            <width>1875</width>
            <usecontrolcoords>true</usecontrolcoords>
            <orientation>horizontal</orientation>
            <itemgap>0</itemgap>
            <onup condition="Control.IsVisible(205)">205</onup>
            <onup>9000</onup>
            <!-- Two conditioned tags routing straight to the actual target button, not
                 condition="Control.IsVisible(300)">300 (the grouplist's own id) relying on its
                 <defaultcontrol> to pick between Resume/Play - live-confirmed that doesn't work:
                 every other <defaultcontrol> in this whole codebase is a single plain value, never
                 conditioned/duplicated, and testing this one actually conditioned (see its own
                 comment, still below) broke the non-in-progress case entirely (landed on Info
                 always, not just when in-progress) - so it silently doesn't support multiple
                 tags the way onup/onright demonstrably do elsewhere in this exact file. -->
            <ondown condition="Control.IsVisible(318)">318</ondown>
            <ondown condition="Control.IsVisible(301)">301</ondown>
            <ondown condition="Control.IsVisible(306)">306</ondown>
            <ondown condition="Control.IsVisible(502)">402</ondown>
            <ondown condition="Control.IsVisible(503)">403</ondown>
            <ondown condition="Control.IsVisible(504)">404</ondown>
            <ondown>noop</ondown>
            <onleft condition="!String.IsEmpty(Container(400).ListItem.Property(left.boundary))">noop</onleft>
            <!-- Other hubs round-robin on: the row holds still, and EpisodesWindow.checkForHeaderFocus() wraps it to the
                 season's last episode (ContinuousEpisodesPaginator.wrap()) - Kodi would wrap only to the last one it holds. -->
            <onleft condition="!String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">noop</onleft>
            <onleft condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">9000</onleft>
            <onright>noop</onright>
            <control type="fixedlist" id="400">
                <!-- focusposition=0: the focused episode pinned to the row's first cell, the row
                     scrolling under it - the same as every other row now (Recommended's hub rows,
                     script-plex-recommended.xml.tpl, explain the tail). Was 1 (the previous episode
                     kept in view on the left), and before that the dead-center 2, which needed the
                     list oversized and negative-shifted (see this row's git history). movement =
                     itemsPerPage - 1, itemsPerPage being (1875 - 544) / 544 + 1 = 3: the last episodes
                     spread to the last whole cell. movement is required alongside focusposition, not
                     optional: a fixedlist with focusposition set but no movement tag pins the list at
                     its first loaded item and never actually scrolls its underlying content to bring
                     focusposition's cell into place, leaving blank space past the end - live-verified
                     elsewhere in this codebase (see git history for the fix). -->
                <focusposition>0</focusposition>
                <movement>2</movement>
                <posx>0</posx>
                <posy>{{ vscale(18) }}</posy>
                <width>1875</width>
                <height>{{ vscale(400) }}</height>
                <onup condition="Control.IsVisible(205)">205</onup>
                <onup>9000</onup>
                <!-- Same fix as this row's own copy above - see its comment. -->
                <ondown condition="Control.IsVisible(318)">318</ondown>
                <ondown condition="Control.IsVisible(301)">301</ondown>
                <ondown condition="Control.IsVisible(306)">306</ondown>
                <ondown condition="Control.IsVisible(502)">402</ondown>
                <ondown condition="Control.IsVisible(503)">403</ondown>
                <ondown condition="Control.IsVisible(504)">404</ondown>
                <ondown>noop</ondown>
                <onleft condition="!String.IsEmpty(Container(400).ListItem.Property(left.boundary))">noop</onleft>
                <onleft condition="!String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">noop</onleft>
                <onleft condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">9000</onleft>
                <onright>noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                <preloaditems>5</preloaditems>
                <!-- ITEM LAYOUT ########################################## -->
                <!-- 512x288 art (was 445x250) and a 544 cell width (was 475) - matches Extras' own art size
                     and inter-item gap (cell width minus art width = 32 on both rows now). Every pixel value
                     below the art itself that used to read 445/250 is grown by the same amount (badge/
                     indicator right-inset, title posy, boundary-marker centering); the leading margin below
                     (was 25, left over from this row's old fixed-center card-fan spacing) is now 5, dropping
                     art to x=113 (105 clip edge + 5 + the inner group's own unchanged 3) to line up with the
                     page's header column/Roles/Extras - see grouplist 500's own comment above for the clip
                     edge and the header block's own comment for the shared x=113 baseline. Gap stays 32
                     either way (cell width minus art width), just redistributed from mostly-leading (28/4)
                     to the same split Seasons' own poster row uses (8/24). -->
                <itemlayout width="544">
                    <control type="group">
                        <posx>5</posx>
                        <posy>{{ vscale(4) }}</posy>
                        {% include "includes/ar16x9_card_shadow.xml.tpl" %}
                        <control type="group">
                            <posx>3</posx>
                            <posy>3</posy>
                            <!-- The placeholder card, under the art while it loads (see hub_itemlayout_poster.xml.tpl) -->
                            <control type="image">
                                <posx>0</posx>
                                <posy>0</posy>
                                <width>512</width>
                                <height>{{ vscale(288) }}</height>
                                <texture>script.plex/masks/ar16x9-mask.png</texture>
                                <colordiffuse>0A333333</colordiffuse>
                            </control>
                            <!-- Tint unfocused episode art in its existing texture draw. -->
                            <control type="image">
                                <posx>0</posx>
                                <posy>0</posy>
                                <width>512</width>
                                <height>{{ vscale(288) }}</height>
                                <texture background="true" diffuse="script.plex/masks/ar16x9-mask.png" fallback="$INFO[ListItem.Property(thumb.fallback)]">$INFO[ListItem.Thumb]</texture>
                                <aspectratio scalediffuse="false">scale</aspectratio>
                                <colordiffuse>FF525252</colordiffuse>
                            </control>
                            <!-- Inset pill, not the old flush-bottom bar: matches Recommended's/Seasons' own
                                 poster progress bar exactly (includes/hub_itemlayout_poster.xml.tpl, itself
                                 matching official Plex's own measured inset) - 8px in from the art's left/
                                 right edges and 3px above its bottom, pill-shaped via progress-bar-mask-496.png
                                 (radius = half the bar's own 5px height). Track and fill share one identical
                                 496x5 box (512 art width minus the 8px inset on each side) - the progress asset itself
                                 (util.getProgressImage(), $INFO[ListItem.Property(progress)]) is already a
                                 fixed-width strip with only its own left portion opaque, so masking it at
                                 full box size gives a clean rounded left cap and a plain straight-cut right
                                 edge wherever the fill ends, no separate inset needed for that. -->
                            {% include "includes/card_progress_bar.xml.tpl" with x=8 & y=280 & w=496 & h=5 & mask="progress-bar-mask-496.png" %}
                            {% include "includes/episode_number.xml.tpl" %}
                            <control type="group">
                                {% include "includes/watched_indicator.xml.tpl" with xoff=512 & wbg_w=40 & wbg_h=32 & check_size=20 %}
                            </control>

                            {% include "includes/ar16x9_boundary.xml.tpl" with boundary_plain=True %}
                        </control>
                    </control>
                </itemlayout>

                <!-- FOCUSED LAYOUT ####################################### -->
                <focusedlayout width="544">
                    <control type="group">
                        <posx>5</posx>
                        <posy>{{ vscale(4) }}</posy>
                        <control type="group">
                            <!-- Grow the card from its leading artwork edge. -->
                            <animation effect="zoom" start="100" end="104" time="100" center="3,{{ vscale(147) }}" reversible="false">Focus</animation>
                            <posx>0</posx>
                            <posy>0</posy>
                            <!-- Neither shadow is gated on Control.HasFocus(400), as the itemlayout's
                                 aren't: this layout draws the row's selected card with the focus elsewhere
                                 too, and the gate - left from when only the focused card had a shadow -
                                 took the shadow off it then. The focus rings (below) stay gated. -->
                            {% include "includes/ar16x9_card_shadow.xml.tpl" %}
                            <control type="group">
                                <posx>3</posx>
                                <posy>3</posy>
                                <!-- The placeholder card, under the art while it loads (see hub_itemlayout_poster.xml.tpl) -->
                                {% include "includes/ar16x9_card_art.xml.tpl" %}
                                <!-- Inset pill, matching itemlayout's own copy above - see that control's own
                                     comment for the full reasoning. -->
                                {% include "includes/card_progress_bar.xml.tpl" with x=8 & y=280 & w=496 & h=5 & mask="progress-bar-mask-496.png" %}
                                {% include "includes/episode_number.xml.tpl" %}
                                <control type="group">
                                    {% include "includes/watched_indicator.xml.tpl" with xoff=512 & wbg_w=40 & wbg_h=32 & check_size=20 %}
                                </control>

                                {% include "includes/ar16x9_boundary.xml.tpl" with boundary_plain=True %}
                            </control>
                            <control type="image">
                                <visible>Control.HasFocus(400) + !Window.IsVisible(script-plex-settings_select_dialog.xml)</visible>
                                <posx>3</posx>
                                <posy>0.5</posy>
                                <width>512</width>
                                <height>{{ vscale(294) }}</height>
                                <texture>script.plex/masks/ring-mask-ar16x9.png</texture>
                                <colordiffuse>FFE9A20D</colordiffuse>
                            </control>
                        </control>
                    </control>
                </focusedlayout>
            </control>
        </control>
        <!-- EPISODES -->

        <!-- Sits directly below the episode row. Like pre_play's button row (see its own posy comment),
             these icons are 80x80 source art (re-cropped from the old 180x145 padded canvas - see
             context.py's own comment on the 70x70/itemgap-0 box re-tune) stretched into a 70x70 box with
             no aspectratio; the opaque glyph still doesn't quite fill that box (~13-19% padding either
             side now, down from ~37-40%), so the box's declared top still isn't quite where the icon
             becomes visible. 332, not the old 307: re-derived the same way pre_play's own posy comment
             derives its 460 (script-plex-pre_play.xml.tpl) - old absolute glyph bottom was
             155(group 50's own posy)+307+77.59(play.png's opaque bottom, scaled into the old 121-tall
             box)=539.59; solving the same equation for the new 70-tall box's own glyph bottom (52.5)
             keeps that same absolute bottom: 155+332+52.5=539.5. -->
        {% block buttons %}
            <control type="group">
                <posy>{{ vscale(332) }}</posy>
                <width>1920</width>
                <height>{{ vscale(145) }}</height>
                <control type="grouplist" id="300">
                    <!-- Single row now, no media.multiple split (on request) - the multi-version
                         button row (old group 1300) and its own dedicated "media" button are gone;
                         choosing between media versions moved to Settings' new Video entry
                         (playersettings.py) instead. -->
                    <visible>!String.IsEmpty(Window.Property(initialized)) + String.IsEmpty(Window.Property(disable_playback))</visible>
                    <!-- Plain single static target, matching every other defaultcontrol in this whole
                         codebase (none of them condition/duplicate this tag) - a conditioned pair here
                         (305 in-progress / 301 otherwise) was tried and live-confirmed broken: it made
                         every case land on 304/Info instead, not just the in-progress one, meaning this
                         tag doesn't actually support multiple/conditioned entries the way onup/onright
                         do elsewhere in this file. The in-progress-aware routing now happens one level
                         up instead, on Container(400)'s own ondown (this row's own comment there) -
                         still needed for the case where this grouplist gets focus some other way (this
                         tag stays the harmless "usually right" fallback, Info being the actual first
                         child only when Play/Resume/Restart are all hidden, e.g. mid-load). -->
                    <defaultcontrol always="true">301</defaultcontrol>
                    <!-- The focus pill begins 8 units inside the first icon cell. -->
                    <posx>45</posx>
                    <posy>0</posy>
                    <width>1000</width>
                    <height>{{ vscale(200) }}</height>
                    <onup>400</onup>
                    <ondown condition="Control.IsVisible(502)">402</ondown>
                    <ondown condition="Control.IsVisible(503)">403</ondown>
                    <ondown condition="Control.IsVisible(504)">404</ondown>
                    <ondown>noop</ondown>
                    <onleft>9000</onleft>
                    <!-- Right stops at the last button: a grouplist without an onright of its own links its
                         last control's Right back to its first (Kodi's CGUIControlGroupList::AddControl). -->
                    <onright>noop</onright>
                    <itemgap>0</itemgap>
                    <orientation>horizontal</orientation>
                    <scrolltime tween="quadratic" easing="out">200</scrolltime>
                    <usecontrolcoords>true</usecontrolcoords>

                    {% with attr = theme.action_row.buttons & hitrect = theme.action_row.hitrect & template = "includes/themed_button.xml.tpl" & ol = "includes/episode_button_label.xml.tpl" %}
                        {% include template with name="info" & id=304 & overlay=True %}
                        {% include ol with id=3040 & visible="Control.HasFocus(304)" & name="info" &
                            string_id=35059 & label_suffix_info="" &
                            label_width=92 & pill_width=154 & group_width=110 &
                            onleft=304 & onright_cond="Control.IsVisible(326)" & onright=326 & onright_else=301
                        %}
                        {% include template with name="pqueue" & id=326 & overlay=True & visible="!String.IsEmpty(Container(400).ListItem.Property(media.multiple)) + String.IsEmpty(Container(400).ListItem.Property(is.boundary))" %}
                        {% include ol with id=3260 & visible="Control.HasFocus(326)" & name="pqueue" &
                            string_id=35448 & label_suffix_info="" &
                            label_width=99 & pill_width=161 & group_width=117 &
                            onleft=326 & onright_cond="Control.IsVisible(318)" & onright=318 & onright_else=301
                        %}
                        <!-- Play/loading/Resume/Restart are mutually exclusive by state: Play once the
                             focused episode's data is loaded and it has no view offset, PlayLoading
                             (306, reused for every state) while that data is still loading, Resume+Restart
                             once loaded with a view offset (in.progress - setProgress(), this file) instead
                             of a single Play button, on request. -->
                        {% include template with name="play" & id=301 & overlay=True &
                            enable="!String.IsEmpty(Window.Property(current_item.loaded)) + String.IsEmpty(Container(400).ListItem.Property(in.progress))" &
                            visible="!String.IsEmpty(Window.Property(current_item.loaded)) + String.IsEmpty(Container(400).ListItem.Property(in.progress))"
                        %}
                        {% include template with name="play" & id=306 & overlay=True &
                                            visible="String.IsEmpty(Window.Property(current_item.loaded))"
                        %}
                        {% include ol with id=3010 & visible="[Control.HasFocus(301) | Control.HasFocus(306)]" & name="play" &
                            string_id=33020 & label_suffix_info="" &
                            label_width=51 & pill_width=113 & group_width=69 &
                            onleft=301 & onright_cond="Control.IsVisible(305)" & onright=305 & onright_else=303
                        %}
                        {% include template with name="resume" & id=318 & overlay=True &
                            visible="!String.IsEmpty(Window.Property(current_item.loaded)) + !String.IsEmpty(Container(400).ListItem.Property(in.progress))"
                        %}
                        <!-- Two variants, not one width covering both: remainingTimeToShortText() (util.py)
                             only ever outputs "Xm" (<=90 min) or "XhYm" (>90) - String.Contains(...,h)
                             tells them apart cheaply, no extra property needed. "Xm left" is a lot
                             shorter than "XhYm left" on average, so one shared width would either waste
                             a lot of space for the common short case or clip the long one - first-pass
                             estimates below, needs the same precise measurement the other buttons got. -->
                        {% include ol with id=3180 & visible="Control.HasFocus(318) + !String.Contains(Container(400).ListItem.Property(resume.timeleft),h)" & name="resume" &
                            string_id=32316 & label_suffix_info="resume.timeleft" &
                            label_width=208 & pill_width=270 & group_width=226 &
                            onleft=318 & onright_cond="Control.IsVisible(305)" & onright=305 & onright_else=303
                        %}
                        {% include ol with id=3183 & visible="Control.HasFocus(318) + String.Contains(Container(400).ListItem.Property(resume.timeleft),h)" & name="resume" &
                            string_id=32316 & label_suffix_info="resume.timeleft" &
                            label_width=237 & pill_width=299 & group_width=255 &
                            onleft=318 & onright_cond="Control.IsVisible(305)" & onright=305 & onright_else=303
                        %}
                        {% include template with name="restart" & id=319 & overlay=True & onleft=318 &
                            visible="!String.IsEmpty(Window.Property(current_item.loaded)) + !String.IsEmpty(Container(400).ListItem.Property(in.progress))"
                        %}
                        {% include ol with id=3190 & visible="Control.HasFocus(319)" & name="restart" &
                            string_id=35061 & label_suffix_info="" &
                            label_width=82 & pill_width=144 & group_width=100 &
                            onleft=319 & onright_cond="Control.IsVisible(305)" & onright=305 & onright_else=303
                        %}
                        <!-- Shuffle beside Play, on every episode (on request): the whole season in random order
                             (shuffleButtonClicked(), episodes.py), whichever episode is selected. -->
                        {% include template with name="shuffle" & id=302 & overlay=True %}
                        {% include ol with id=3020 & visible="Control.HasFocus(302)" & name="shuffle" &
                            string_id=32935 & label_suffix_info="" &
                            label_width=84 & pill_width=146 & group_width=102 &
                            onleft=302 & onright=303
                        %}
                        <!-- Add to / Remove from watchlist (308/309, as on Seasons and Pre-play), a skipChildren
                             show's card only: that show never opens its own screen (opener.showClicked()), where the
                             pair sits after Play/Resume/Restart as here (script-plex-seasons.xml.tpl). Labels as
                             Seasons'. -->
                        {% include "includes/wl_add_remove_buttons.xml.tpl" with skip_children_card=True %}
                        {% include ol with id=3080 & visible="Control.HasFocus(308)" & name="watchlist" &
                            string_id=35062 & label_suffix_info="" &
                            label_width=181 & pill_width=243 & group_width=199 &
                            onleft=308 & onright_cond="Control.IsVisible(305)" & onright=305 & onright_else=303
                        %}
                        {% include ol with id=3090 & visible="Control.HasFocus(309)" & name="watchlisted" &
                            string_id=34011 & label_suffix_info="" &
                            label_width=255 & pill_width=317 & group_width=273 &
                            onleft=309 & onright_cond="Control.IsVisible(305)" & onright=305 & onright_else=303
                        %}
                        {% include template with name="settings" & id=305 & overlay=True & visible="!String.IsEmpty(Window.Property(current_item.loaded)) + String.IsEmpty(Container(400).ListItem.Property(is.boundary))" %}
                        {% include "includes/media_settings_label.xml.tpl" with id=3050 & visible="Control.HasFocus(305)" & button_id=305 & onright=303 %}
                        <!-- Additional actions for the selected episode. -->
                        {% include template with name="more" & id=303 & overlay=True %}
                        {% include ol with id=3030 & visible="Control.HasFocus(303)" & name="more" &
                            string_id=32307 & label_suffix_info="" &
                            label_width=61 & pill_width=123 & group_width=79 &
                            onleft=303 & onright=""
                        %}
                    {% endwith %}
                </control>
            </control>
        {% endblock %}
    </control>

    <!-- Roles/Extras: supplementary info, unlike the episode row and its buttons above. This grouplist
         auto-stacks its direct children (502/503) purely by height and skips them entirely when their
         <visible> condition is false, so an empty Roles section doesn't leave a gap before Extras. 865, not
         derived from the episode row group's own posy+height any more (it used to exactly equal 373 + 492,
         back when this row sat directly under it) - the episode row group was bumped down 90px on request
         (see that control's own comment) but this one was deliberately left in place, so the two are no
         longer adjacent the way the math used to imply; 865 is now just this row's own fixed value, relative
         to group 50's origin same as the episode row group above. The Related row (504) used to show for
         every episode, duplicating Seasons' own Related row exactly, and was removed; it's back for a
         skipChildren show's season card only, the one case with no Seasons screen to show it. -->
    {% include "includes/hub_row_recipe_comment.xml.tpl" %}
    <control type="grouplist" id="60">
        <visible>!String.IsEmpty(Window.Property(initialized))</visible>
        <posx>0</posx>
        <posy>{{ vscale(865) }}</posy>
        <width>1920</width>
        <height>{{ vscale(1800) }}</height>

        <onup condition="Control.IsVisible(205)">205</onup>
        <onup>200</onup>
        <!-- 5, not 0: matches Seasons' own Roles/Extras/Related gap (script-plex-seasons.xml.tpl id 60). -->
        <itemgap>5</itemgap>

        <!-- ROLES -->
        <control type="group" id="502">
            <visible>Integer.IsGreater(Container(402).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <defaultcontrol>402</defaultcontrol>
            <width>1920</width>
            <!-- 405 = 86 + art 240 + 9 + caption 60 + 10 - see the SHARED HUB-ROW RECIPE at grouplist 60 above. The old 420 was
                 400 + 20 to cancel the -20 posy this row's label and Extras' both used; with every
                 heading on the shared recipe at posy 0 there is nothing left to cancel.
                 Superseded, kept for the history: the grouplist (id 60) stacks siblings purely by this declared height, and
                 Extras' own label (group 503 below) picked up the same -20 posy this group's label
                 already used, so that it lands at the same height as this one when Roles is hidden and
                 Extras ends up first in the stack. That shift also pulled Extras' group start 20px closer
                 when Roles IS visible though (unwanted, live-reported) - this group's own label sits at a
                 fixed offset from its own top regardless of its declared height, so growing this by the
                 same 20 pushes Extras back down to its original spacing there without moving anything
                 about Roles' own layout (a plain group's declared height is informational for stacking,
                 not a clip). -->
            <height>{{ vscale(405) }}</height>
            <control type="label">
                <!-- posx=53, not 60: lands at absolute x=113 (group 50's own posx=60 + this 53), matching
                     the episode row/header block's shared baseline above rather than Seasons' own raw
                     x=115 (its label sits directly on its own list's art start, see that control's own
                     comment) - see the list's own comment below for the matching clip-edge shift. Style
                     still matches Seasons: font30_title/FFD2CCCE/66000000 shadow/no uppercase, not the old
                     FFFFFFFF+uppercase treatment. -->
                <posx>53</posx>
                <posy>0</posy>
                <width>1000</width>
                <height>{{ vscale(80) }}</height>
                <font>font30_title</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>FFD2CCCE</textcolor>
                <shadowcolor>66000000</shadowcolor>
                <label>$ADDON[{{ core.addon_id }} 33609]</label>
            </control>
            <control type="fixedlist" id="402">
                <!-- 45 = 113 - group 50's own posx=60 - the itemlayout's own 5+3 left margin. This
                     screen's group 50 sits 8px right of Seasons', so its lists sit 8px left of Seasons'
                     53 and both land on the same absolute x=113 - see the SHARED HUB-ROW RECIPE at grouplist 60 above. -->
                <posx>45</posx>
                <posy>{{ vscale(22) }}</posy>
                <width>1875</width>
                <height>{{ vscale(380) }}</height>
                <!-- Same fix as Container(400)'s own copy of this (script-plex-episodes.xml.tpl's own
                     button row comment) - routes straight to the actual button (Resume/Play), not the
                     grouplist id relying on its unreliable defaultcontrol. -->
                <onup condition="Control.IsVisible(318)">318</onup>
                <onup condition="Control.IsVisible(301)">301</onup>
                <onup condition="Control.IsVisible(306)">306</onup>
                <onup>400</onup>
                <!-- Related (404) is a skipChildren show's season card only, and can be there without Extras -->
                <ondown condition="Control.IsVisible(503)">403</ondown>
                <ondown condition="Control.IsVisible(504)">404</ondown>
                <ondown>noop</ondown>
                <!-- Other hubs round-robin (hubs_round_robin_other, published by Home as script.plex.wrap.rows): on, none of
                     these moves holds, so Kodi wraps the row both ways (CGUIBaseContainer::OnLeft()/OnRight()). -->
                <onleft condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">9000</onleft>
                <!-- Hard stop, not Kodi's native wrap-to-first-item - matches Seasons' own Roles list. -->
                <onright condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                {% include "includes/hub_row_focus.xml.tpl" with w=1875 & slot=270 & per=6 %}
                <!-- ITEM LAYOUT: the shared cast & crew tile (includes/role_tile.xml.tpl) -->
                <itemlayout width="270">
                    {% include "includes/role_tile.xml.tpl" with list_id=402 & focused=False & py=61 %}
                </itemlayout>
                <focusedlayout width="270">
                    {% include "includes/role_tile.xml.tpl" with list_id=402 & focused=True & py=61 %}
                </focusedlayout>
            </control>
        </control>
        <!-- ROLES -->

        <!-- EXTRAS -->
        <control type="group" id="503">
            <visible>Integer.IsGreater(Container(403).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <!-- 450, not 360: matches Seasons' own bump (script-plex-seasons.xml.tpl id 502) when its art
                 grew to 512x288 (Pre-play's own recipe). -->
            <height>{{ vscale(453) }}</height>
            <width>1920</width>
            <control type="label">
                <!-- posx=53, style FFD2CCCE/no uppercase - matches Seasons' own Extras label style, but
                     lands at x=113 not Seasons' own x=115 (see the Roles label's own comment above).
                     posy=0: the -20 that used to sit here levelled this label against Roles' own -20
                     for the case where Roles is hidden and Extras reflows up to take its place. Every
                     heading now sits at posy 0 of its own row, so a hidden row contributes nothing and
                     the next one's heading lands in exactly the same place with no offset to match. -->
                <posx>53</posx>
                <posy>0</posy>
                <width>1000</width>
                <height>{{ vscale(80) }}</height>
                <font>font30_title</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>FFD2CCCE</textcolor>
                <shadowcolor>66000000</shadowcolor>
                <label>$INFO[Window.Property(extras.header)]</label>
            </control>
            <control type="fixedlist" id="403">
                <!-- 45: same derivation as the Roles list above - see the SHARED HUB-ROW RECIPE at grouplist 60 above. -->
                <posx>45</posx>
                <posy>{{ vscale(22) }}</posy>
                <width>1875</width>
                <height>{{ vscale(430) }}</height>
                <onup condition="Control.IsVisible(502)">402</onup>
                <onup condition="Control.IsVisible(318)">318</onup>
                <onup condition="Control.IsVisible(301)">301</onup>
                <onup condition="Control.IsVisible(306)">306</onup>
                <onup>400</onup>
                <!-- Related (404) only on a skipChildren show's season card (see that row), else a
                     self-loop: Extras is the last row everywhere else. -->
                <ondown condition="Control.IsVisible(504)">404</ondown>
                <ondown>403</ondown>
                <onleft condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">9000</onleft>
                <!-- Hard stop, not Kodi's native wrap-to-first-item - matches Seasons' own Extras list. -->
                <onright condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                {% include "includes/hub_row_focus.xml.tpl" with w=1875 & slot=544 & per=3 %}
                {% include "includes/extras_card_layouts.xml.tpl" with screen="episodes" & list_id=403 %}
            </control>
        </control>
        <!-- EXTRAS -->

        <!-- RELATED: a skipChildren show's season card only (EpisodesWindow.fillRelated(), episodes.py).
             Such a show never shows its show screen (opener.showClicked()), where this row normally
             lives, so its card stands in for it. Built like Seasons' own Related row
             (script-plex-seasons.xml.tpl), 8px left like every list on this screen. -->
        <control type="group" id="504">
            <visible>Integer.IsGreater(Container(404).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <defaultcontrol>404</defaultcontrol>
            <width>1920</width>
            <height>{{ vscale(525) }}</height>
            <control type="label">
                <!-- posx=53: the shared hub-row heading column, landing at absolute x=113 - see the
                     Roles label's own comment above. -->
                <posx>53</posx>
                <posy>0</posy>
                <width>1000</width>
                <height>{{ vscale(80) }}</height>
                <font>font30_title</font>
                <align>left</align>
                <aligny>center</aligny>
                <!-- Matches the season count label's own style: font30_title, no uppercase. -->
                <textcolor>FFD2CCCE</textcolor>
                <shadowcolor>66000000</shadowcolor>
                <label>$INFO[Window.Property(related.header)]</label>
            </control>
            <control type="fixedlist" id="404">
                <!-- 45: same derivation as the Roles list above - see the SHARED HUB-ROW RECIPE at grouplist 60 above. -->
                <posx>45</posx>
                <posy>{{ vscale(22) }}</posy>
                <width>1875</width>
                <height>{{ vscale(500) }}</height>
                <onup condition="Control.IsVisible(503)">403</onup>
                <onup condition="Control.IsVisible(502)">402</onup>
                <onup condition="Control.IsVisible(318)">318</onup>
                <onup condition="Control.IsVisible(301)">301</onup>
                <onup condition="Control.IsVisible(306)">306</onup>
                <onup>400</onup>
                <ondown>404</ondown>
                <!-- Plain onleft to the sidebar - RelatedPaginator (pagination.py) is append-only now
                     (loaded items are never discarded/re-fetched), so there's no left-pagination boundary
                     marker to special-case any more; scrolling back left is just native list navigation
                     through items that are still there. -->
                <onleft>9000</onleft>
                <onright>noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                {% include "includes/hub_row_focus.xml.tpl" with w=1875 & slot=272 & per=6 %}
                {% include "includes/related_hub_cards.xml.tpl" with id=404 & markers=True & screen="episodes" %}
            </control>
        </control>
        <!-- RELATED -->

    </control>
</control>
    <!-- PM4K's progress bar (EpisodesWindow.PROGRESS_IMAGE_ID): kept so the window finds it, hidden as on pre-play -->
    <control type="image" id="250">
        <visible>false</visible>
        <width>1</width>
        <height>8</height>
        <texture>script.plex/white-square.png</texture>
    </control>
{% endblock content %}

{# widget sits at the header's far right, past the tabs, so the header runs tabs -> widget. #}
{% block header_audiowidget_onleft %}<onleft condition="Control.IsVisible(205)">205</onleft><onleft>9000</onleft>{% endblock %}

{% block header_middle_add %}
    {% include "includes/season_tabs.xml.tpl" with episodes=True %}
{% endblock %}
