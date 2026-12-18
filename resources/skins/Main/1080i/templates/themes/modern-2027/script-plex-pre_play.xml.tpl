{% extends "default.xml.tpl" %}
{# Slots the persistent sidebar rail in at the header's left. Its server/user buttons are ids
   9003/9002, handled with the section list below (windowutils.SidebarMixin). The rail itself is NOT filled in via default.xml.tpl's header_sidebar
   block - that block sits inside header group 200, which slides off-screen on scroll
   (header_anim above it), and the rail must stay fixed. Instead header is overridden here to
   render default's header via super() and then append the rail outside/after it, mirroring
   why library.xml.tpl's sidebar include sits outside its own group 200. #}
{% block backgroundcolor %}<backgroundcolor>0xff111111</backgroundcolor>{% endblock %}
{% block header_clock %}{% include "includes/adaptive_clock_and_wordmark.xml.tpl" %}{% endblock %}
{% block header %}
    {% with rail_header = True %}{{ super() }}{% endwith %}
    {% include "includes/sidebar.xml.tpl" %}
{% endblock header %}
{% block content %}
<control type="group" id="50">
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    <!-- -377, not -300: this is the base offset for the whole hub-row ladder, and it is the only
         thing that can position the FIRST row - Roles is hub.focus tier 0 (preplay.py sets
         controlID - 400) and the first tier animation below is gated on hub.focus>0, so nothing
         fires when Roles is focused. 302 - the 678 stack origin (group 50's own 135 + grouplist
         60's 543) = -377, which lands every row's heading box on y=302, matching Artist. Group 50
         and the header (group 200) no longer slide by the same amount, which is fine: the header
         is 135 tall and default.xml.tpl's header_anim already takes it fully off-screen at -300. -->
    <animation effect="slide" end="0,{{ vscale(-377) }}" time="200" tween="quadratic" easing="out" condition="!String.IsEmpty(Window.Property(on.extras))">Conditional</animation>


    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),0) + Control.IsVisible(500)" reversible="true">
        <!-- 410 = Roles's own footprint (405 + grouplist 60's itemgap 5) - this tier's job is to scroll exactly one row, so every heading lands on y=302. -->
        <effect type="slide" end="0,{{ vscale(-410) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),1) + Control.IsVisible(501)" reversible="true">
        <!-- 341 = Reviews's own footprint (336 + grouplist 60's itemgap 5) - this tier's job is to scroll exactly one row, so every heading lands on y=302. -->
        <effect type="slide" end="0,{{ vscale(-341) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),2) + Control.IsVisible(502)" reversible="true">
        <!-- 458 = Extras's own footprint (453 + grouplist 60's itemgap 5) - this tier's job is to scroll exactly one row, so every heading lands on y=302. -->
        <effect type="slide" end="0,{{ vscale(-458) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),3) + Control.IsVisible(503)" reversible="true">
        <!-- 530 = Related's own footprint (525 + grouplist 60's itemgap 5) - this tier's job is to scroll exactly one row, so every heading lands on y=302. -->
        <effect type="slide" end="0,{{ vscale(-530) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),4) + Control.IsVisible(504)" reversible="true">
        <!-- 530 = Coll. Hub 1's own footprint (525 + grouplist 60's itemgap 5) - this tier's job is to scroll exactly one row, so every heading lands on y=302. -->
        <effect type="slide" end="0,{{ vscale(-530) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <animation type="Conditional" condition="Integer.IsGreater(Window.Property(hub.focus),5) + Control.IsVisible(505)" reversible="true">
        <!-- 530 = Coll. Hub 2's own footprint (525 + grouplist 60's itemgap 5) - this tier's job is to scroll exactly one row, so every heading lands on y=302. -->
        <effect type="slide" end="0,{{ vscale(-530) }}" time="200" tween="quadratic" easing="out"/>
    </animation>

    <!-- posx=52, not 60: 60 cleared the collapsed sidebar rail's icon column (matching the same
         resting-position shift Home/Library made when they adopted the rail - e.g.
         script-plex-posters.xml.tpl's group 50 also moved from 0 to 60), but measured against real
         official Plex screenshots the resulting content column sat a consistent ~8px right of
         Plex's own (median x=122-123 here vs. x=114-115 there, measured per synopsis text row
         across two titles). 52 closes that gap. Every child below is positioned relative to this
         group, so the shift applies uniformly without touching any of their own pixel-tuned
         offsets - except includes/media_info_pills.xml.tpl's posx, which deliberately cancels this
         exact value to stay flush with the screen's right edge and must move with it (see that
         include's own call below). -->
    <posx>52</posx>
    <!-- posy=135, not the old 155: matches script-plex-recommended.xml.tpl's own hero-info overlay
         group exactly - the absolute origin right under the header bar (itself vscale(135) tall) -
         so the clearlogo/metadata/summary block (block details below, at its own local posy=0) lands
         at the same absolute y on both screens, instead of the 20px-lower position the old 155
         baseline put it at. Every other child of this group that used to be positioned against that
         155 baseline (the button row below, id 60's grouplist further down) has had its own posy
         bumped by the same 20px so their absolute positions - and their spacing relative to the
         details block above them - stay exactly where they were; only the details block itself
         actually moved. -->
    <posy>{{ vscale(125) }}</posy>
    <defaultcontrol>300</defaultcontrol>

    {% block buttons %}
        <control type="grouplist" id="300">
            <animation effect="fade" start="0" end="100" time="200" reversible="true">VisibleChange</animation>
            <visible>!String.IsEmpty(Window.Property(initialized))</visible>
            <defaultcontrol>302</defaultcontrol>
            <!-- The focus pill starts 8px inside the icon cell. Align its left edge
                 with the title and metadata at x=61 within group 50. -->
            <posx>53</posx>
            <!-- 460, not the old 435 (raised to sit under the (now higher, narrower) summary box like
                 official Plex's own button row does, instead of being anchored a fixed distance above the
                 cast row below - still true, unrelated to the value itself). The button textures used to
                 be 180x145 source art stretched into a 152x121 box with no aspectratio, with play.png's
                 opaque pixels reaching row 92 of 145 (~77.59px once stretched to 121) - now 80x80 art
                 (re-cropped, see posx's own comment above) into a 70x70 box, opaque pixels reaching row 60
                 of 80 (~52.5px once stretched to 70). This group sits inside id 50 (posy 135, see that
                 control's own comment on the 20px rebase), so re-solving for the same absolute glyph
                 bottom as before (135+435+77.59=647.59) against the new 52.5 offset keeps the icon's
                 visible bottom unchanged: 135+460+52.5=647.5. -->
            <posy>{{ vscale(460) }}</posy>
            <width>1000</width>
            <height>{{ vscale(145) }}</height>
            <onup>noop</onup>
            <ondown>400</ondown>
            <onleft>9000</onleft>
            <!-- Right stops at the last button: a grouplist without an onright of its own links its
                 last control's Right back to its first (Kodi's CGUIControlGroupList::AddControl). -->
            <onright>noop</onright>
            <itemgap>0</itemgap>
            <orientation>horizontal</orientation>
            <scrolltime tween="quadratic" easing="out">200</scrolltime>
            <usecontrolcoords>true</usecontrolcoords>

            <!-- Label-on-focus pill overlays (each its button's id x 10) below: same treatment/recipe Episodes'/
                 Seasons'/library-posters' own button rows already have (episode_button_label.xml.tpl -
                 see button-label-overlay-recipe). Info/Play/Add-remove-watchlist/More
                 reuse those rows' own $ADDON strings/measured widths since it's the same label text;
                 Trailer is new here (string 35064 "Watch trailer", measured 140px, same +4px buffer
                 convention as every other call site as of 2026-09-04 - see that recipe). No overlay
                 for the watchlist-availability dynamic play states (2302-2305, wl_dynamic_buttons.xml.tpl)
                 - matching Seasons' own scope, never given one either. onleft on each overlay is its
                 own button's id, onright the next button in the row - mirroring the neighbours plain
                 usecontrolcoords geometric nav would already resolve to, since none of the real
                 buttons below pass explicit onleft/onright of their own to literally copy. -->
            {% with attr = theme.action_row.buttons & hitrect = theme.action_row.hitrect & template = "includes/themed_button.xml.tpl" & ol = "includes/episode_button_label.xml.tpl" %}
                {% include template with name="info" & id=304 & overlay=True & visible="String.IsEmpty(Window.Property(disable_playback))" %}
                {% include ol with id=3040 & visible="Control.HasFocus(304)" & name="info" &
                    string_id=35059 & label_suffix_info="" &
                    label_width=92 & pill_width=154 & group_width=110 &
                    onleft=304 & onright=302
                %}
                <!-- Play / Resume+Restart are mutually exclusive by state, the same split Episodes'
                     own button row uses (script-plex-episodes.xml.tpl): a single Play until the video
                     has a view offset, then a dedicated Resume and Restart pair instead, on request.
                     The state comes from Window.Property(in.progress) here rather than Episodes'
                     Container(400).ListItem.Property of the same name - this screen's subject is the
                     window's own single video (setInfo(), preplay.py), not a row's selected item.
                     Ids as every button row's: Play 302, Resume 305, Restart 307 (PrePlayWindow, preplay.py). -->
                {% include template with name="play" & id=302 & overlay=True & visible="String.IsEmpty(Window.Property(unavailable)) + String.IsEmpty(Window.Property(disable_playback)) + String.IsEmpty(Window.Property(in.progress))" %}
                {% include ol with id=3020 & visible="Control.HasFocus(302)" & name="play" &
                    string_id=33020 & label_suffix_info="" &
                    label_width=51 & pill_width=113 & group_width=69 &
                    onleft=302 & onright_cond="Control.IsVisible(326)" & onright=326 & onright_else=303
                %}
                {% include template with name="resume" & id=305 & overlay=True & visible="String.IsEmpty(Window.Property(unavailable)) + String.IsEmpty(Window.Property(disable_playback)) + !String.IsEmpty(Window.Property(in.progress))" %}
                <!-- Two width variants, not one covering both - straight copy of Episodes' own pair,
                     same label text, same font, same suffix: remainingTimeToShortText() (util.py) only
                     ever emits "Xm" (<=90 min) or "XhYm", and String.Contains(...,h) tells them apart
                     without another property. label_suffix_wprop, not label_suffix_info: the time-left
                     text is a window property on this screen (see the block comment above). -->
                {% include ol with id=3050 & visible="Control.HasFocus(305) + !String.Contains(Window.Property(resume.timeleft),h)" & name="resume" &
                    string_id=32316 & label_suffix_wprop="resume.timeleft" &
                    label_width=208 & pill_width=270 & group_width=226 &
                    onleft=305 & onright=307
                %}
                {% include ol with id=3053 & visible="Control.HasFocus(305) + String.Contains(Window.Property(resume.timeleft),h)" & name="resume" &
                    string_id=32316 & label_suffix_wprop="resume.timeleft" &
                    label_width=237 & pill_width=299 & group_width=255 &
                    onleft=305 & onright=307
                %}
                {% include template with name="restart" & id=307 & overlay=True & visible="String.IsEmpty(Window.Property(unavailable)) + String.IsEmpty(Window.Property(disable_playback)) + !String.IsEmpty(Window.Property(in.progress))" %}
                {% include ol with id=3070 & visible="Control.HasFocus(307)" & name="restart" &
                    string_id=35061 & label_suffix_info="" &
                    label_width=82 & pill_width=144 & group_width=100 &
                    onleft=307 & onright_cond="Control.IsVisible(326)" & onright=326 & onright_else=303
                %}
                {% include template with name="pqueue" & id=326 & overlay=True & visible="!String.IsEmpty(Window.Property(media.multiple))" %}
                {% include ol with id=3260 & visible="Control.HasFocus(326)" & name="pqueue" &
                    string_id=35448 & label_suffix_info="" &
                    label_width=99 & pill_width=161 & group_width=117 &
                    onleft=326 & onright=303
                %}
                {% include "includes/wl_dynamic_buttons.xml.tpl" %}
                {% include template with name="trailer" & id=303 & overlay=True & visible="!String.IsEmpty(Window.Property(trailer.button))" %}
                {% include ol with id=3030 & visible="Control.HasFocus(303)" & name="trailer" &
                    string_id=35064 & label_suffix_info="" &
                    label_width=145 & pill_width=207 & group_width=163 &
                    onleft=303 & onright=308
                %}
                {% include "includes/wl_add_remove_buttons.xml.tpl" %}
                {% include ol with id=3080 & visible="Control.HasFocus(308)" & name="watchlist" &
                    string_id=35062 & label_suffix_info="" &
                    label_width=181 & pill_width=243 & group_width=199 &
                    onleft=308 & onright=309
                %}
                {% include ol with id=3090 & visible="Control.HasFocus(309)" & name="watchlisted" &
                    string_id=34011 & label_suffix_info="" &
                    label_width=255 & pill_width=317 & group_width=273 &
                    onleft=309 & onright_cond="Control.IsVisible(325)" & onright=325 & onright_else=306
                %}
                {% include template with name="settings" & id=325 & overlay=True & visible="String.IsEmpty(Window.Property(unavailable)) + String.IsEmpty(Window.Property(disable_playback))" %}
                {% include "includes/media_settings_label.xml.tpl" with id=3250 & visible="Control.HasFocus(325)" & button_id=325 & onright=306 %}
                <!-- Additional movie actions. -->
                {% include template with name="more" & id=306 & overlay=True & visible="String.IsEmpty(Window.Property(disable_playback))" %}
                {% include ol with id=3060 & visible="Control.HasFocus(306)" & name="more" &
                    string_id=32307 & label_suffix_info="" &
                    label_width=61 & pill_width=123 & group_width=79 &
                    onleft=306
                %}
            {% endwith %}

        </control>
    {% endblock %}

    {% block details %}
        <control type="group">
            <posx>0</posx>
            <posy>0</posy>
            <width>1920</width>
            <height>{{ vscale(600) }}</height>
            <!-- Keep the text-only title at its original position. -->
            {% include "includes/detail_title_label.xml.tpl" with title_property="title" %}
            <!-- 722x162, matching script-plex-recommended.xml.tpl's own hero-info clearlogo box exactly
                 (bumped from the original 616x109 on request, for consistency between the two screens).
                 preplay.py's CLEAR_LOGO_DIM requests the transcoded clearlogo at this same 722x162 size. -->
            <control type="image">
                <visible>!String.IsEmpty(Window.Property(clear.logo))</visible>
                <posx>61</posx>
                <posy>0</posy>
                <width>722</width>
                <height>{{ vscale(162) }}</height>
                <aspectratio align="left" aligny="bottom">keep</aspectratio>
                <texture background="true">$INFO[Window.Property(clear.logo)]</texture>
            </control>
            {% include "includes/pp_meta_row.xml.tpl" with logo_shift=5 %}

            {% include "includes/critic_audience_row.xml.tpl" with source="Window.Property" & x=61 & y=224 & logo_shift=8 & ratings_id=7850 %}
            {% block summary %}
                <control type="textbox">
                    <animation effect="slide" end="0,{{ vscale(-30) }}" time="0" condition="!Control.IsVisible(7850)">Conditional</animation>
                    <posx>61</posx>
                    <posy>{{ vscale(265) }}</posy>
                    <animation effect="slide" end="0,{{ vscale(12) }}" time="0" condition="!String.IsEmpty(Window.Property(clear.logo))">Conditional</animation>
                    <width>813</width>
                    <height>{{ vscale(90) }}</height>
                    <font>font10</font>
                    <align>left</align>
                    <textcolor>FFD2CCCE</textcolor>
                    <shadowcolor>66000000</shadowcolor>
                    <scrolltime>200</scrolltime>
                    <autoscroll delay="2000" time="2000" repeat="10000">!Control.HasFocus(13)</autoscroll>
                    <label>$INFO[Window.Property(summary)]</label>
                </control>
            {% endblock %}
            <!-- The streams have their own line between the summary and actions. -->
            <control type="group">
                <posy>{{ vscale(30) }}</posy>
            {% block streams %}
                {% include "includes/media_info_pills.xml.tpl" with posx=61 & posy=355 & row_width=1300 & align_left=True %}
            {% endblock %}
            </control>
        </control>
    {% endblock %}

    {% include "includes/hub_row_recipe_comment.xml.tpl" %}
    <control type="grouplist" id="60">
        <posx>0</posx>
        <!-- 543, not the old 562: moved up 19px so the gap from the button row's bottom edge to the
             first heading box matches Seasons'. The buttons end at 460 + 70 (grouplist 300's own posy
             plus the modern theme's 70px button height) = 530, and Seasons sits its first label's 80px
             box 13px below that same edge, so 530 + 13 = 543. Seasons and Episodes are deliberately
             tuned and were left alone; this screen and Artist were brought to Seasons' value.
             History: 562 was 540->560 (compensating group 50's own posy rebase 155 -> 135, so this row
             kept its absolute position) plus two 1px nudges on 2026-09-04. -->
        <posy>{{ vscale(543) }}</posy>
        <width>1920</width>
        <height>{{ vscale(3400) }}</height>

        <!-- the button row empty (a Discover film, the Watchlist off, no trailer): the sidebar -->
        <onup condition="!String.IsEmpty(Window.Property(disable_playback)) + String.IsEmpty(Window.Property(watchlist_enabled)) + String.IsEmpty(Window.Property(trailer.button))">9000</onup>
        <onup>300</onup>
        <itemgap>5</itemgap>

        <!-- ROLES -->
        <control type="group" id="500">
            <visible>Integer.IsGreater(Container(400).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <defaultcontrol>400</defaultcontrol>
            <width>1920</width>
            <!-- 460, not the old 416 (+44, same delta as id 400's own list height bump below): the
                 Roles art grew 200->244 to match Episodes/Seasons (2026-09-04, on request), so this
                 needs the same extra room or Reviews (stacked right after via this grouplist's own
                 itemgap=0 auto-stacking) would inherit a too-tight gap. -->
            <height>{{ vscale(405) }}</height>
            <!-- Same heading pattern/string ("Credits", 33609) as the episode screen's own Roles section
                 (script-plex-episodes.xml.tpl id 502) and seasons.xml.tpl id 501 - Plex was missing one
                 here entirely. -->
            <control type="label">
                <posx>61</posx>
                <posy>0</posy>
                <width>1000</width>
                <height>{{ vscale(80) }}</height>
                <font>font30_title</font>
                <align>left</align>
                <aligny>center</aligny>
                <!-- Matches Episodes'/Seasons' own Roles heading style: font30_title, 66000000 shadow, no
                     uppercase (script-plex-seasons.xml.tpl id 401's own label, script-plex-episodes.xml.tpl
                     id 502's own label - normalized here 2026-09-04, on request). -->
                <textcolor>FFD2CCCE</textcolor>
                <shadowcolor>66000000</shadowcolor>
                <label>$ADDON[{{ core.addon_id }} 33609]</label>
            </control>
            <control type="fixedlist" id="400">
                <!-- 53 = 113 - group 50's own posx=52 - the itemlayout's own 5+3 left margin, putting
                     the clip edge on x=105. That is 39px clear of the collapsed sidebar rail, whose
                     widest icon ends at x=66, so departing cards clip in open space rather than
                     mid-icon - see the SHARED HUB-ROW RECIPE at grouplist 60 above. -->
                <posx>53</posx>
                <posy>{{ vscale(22) }}</posy>
                <width>1867</width>
                <!-- 454, not the old 410 (+44, the same delta as the art's own 200->244 growth below) -
                     keeps Reviews (stacked right after via grouplist 60's auto-stacking) from
                     inheriting a too-tight gap now that Roles' own content is taller. -->
                <height>{{ vscale(380) }}</height>
                <onup condition="!String.IsEmpty(Window.Property(disable_playback)) + String.IsEmpty(Window.Property(watchlist_enabled)) + String.IsEmpty(Window.Property(trailer.button))">9000</onup>
                <onup>300</onup>
                <ondown>401</ondown>
                <!-- Other hubs round-robin (hubs_round_robin_other, published by Home as script.plex.wrap.rows): on, none of
                     these moves holds, so Kodi wraps the row both ways (CGUIBaseContainer::OnLeft()/OnRight()). -->
                <onleft condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">9000</onleft>
                <!-- Hard stop, not Kodi's native wrap-to-first-item: a list with no onright wraps
                     (the user, 2026-10-08) - as Seasons' and Episodes' own cast rows already stop. -->
                <onright condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                {% include "includes/hub_row_focus.xml.tpl" with w=1867 & slot=270 & per=6 %}
                <!-- ITEM LAYOUT: the shared cast & crew tile (includes/role_tile.xml.tpl) -->
                <itemlayout width="270">
                    {% include "includes/role_tile.xml.tpl" with list_id=400 & focused=False & py=61 %}
                </itemlayout>
                <focusedlayout width="270">
                    {% include "includes/role_tile.xml.tpl" with list_id=400 & focused=True & py=61 %}
                </focusedlayout>
            </control>
        </control>
        <!-- /ROLES -->

        <!-- REVIEWS -->
        <control type="group" id="501">
            <visible>Integer.IsGreater(Container(401).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <defaultcontrol>401</defaultcontrol>
            <width>1920</width>
            <!-- 376, not 446: reduced by the same 70px the review card/textbox shrank by below, so
                 the next section (Extras, id 502) doesn't inherit a dead gap. -->
            <height>{{ vscale(336) }}</height>
            <control type="label">
                <posx>61</posx>
                <posy>0</posy>
                <width>1000</width>
                <height>{{ vscale(80) }}</height>
                <font>font30_title</font>
                <align>left</align>
                <aligny>center</aligny>
                <!-- Same heading style as Roles/Extras/Related below - font30_title, 66000000 shadow, no
                     uppercase, matching Episodes'/Seasons' own section headers (normalized 2026-09-04,
                     on request) - Reviews has no direct Episodes/Seasons counterpart to copy verbatim
                     from, so this just applies their shared convention. -->
                <textcolor>FFD2CCCE</textcolor>
                <shadowcolor>66000000</shadowcolor>
                <label>$ADDON[{{ core.addon_id }} 32953]</label>
            </control>
            <control type="fixedlist" id="401">
                <!-- 53: same derivation as every other list here - see the SHARED HUB-ROW RECIPE at grouplist 60 above. This row has no
                     inner group, so the recipe's 3px art inset is applied to the card and its content
                     block directly instead. -->
                <posx>53</posx>
                <posy>{{ vscale(22) }}</posy>
                <width>1867</width>
                <height>{{ vscale(310) }}</height>
                <onup>400</onup>
                <ondown>402</ondown>
                <onleft condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">9000</onleft>
                <onright condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                {% include "includes/hub_row_focus.xml.tpl" with w=1867 & slot=537 & per=3 %}
                <!-- ITEM LAYOUT ########################################## -->
                <itemlayout width="537">
                    <control type="group">
                        <!-- 5 + the card's own 3px inset below = the recipe's 8px left margin. -->
                        <posx>5</posx>
                        <posy>{{ vscale(61) }}</posy>
                        <control type="image">
                            <posx>3</posx>
                            <posy>{{ vscale(3) }}</posy>
                            <width>505</width>
                            <height>{{ vscale(240) }}</height>
                            <!-- Reuses the real ar16x9 art mask (script.plex/masks/ar16x9-mask.png) as a
                                 diffuse mask over a plain white square, not border-sliced - matches how
                                 this same mask is used everywhere else in this codebase (e.g. the episode
                                 carousel's own dimming overlay, script-plex-episodes.xml.tpl), all plain
                                 diffuse+stretch with no border. A border=20 9-slice was tried first, but
                                 it renders the mask's native-resolution corner (781x440 canvas) unstretched
                                 at that same pixel size regardless of this card's much smaller box - a
                                 visibly different, chunkier corner than the same mask produces when scaled
                                 down with the rest of the image, which is what every other use of this
                                 mask in the codebase actually does. -->
                            <texture>script.plex/masks/ar16x9-mask.png</texture>
                            <colordiffuse>60000000</colordiffuse>
                        </control>
                        <control type="group">
                            <posx>23</posx>
                            <posy>{{ vscale(23) }}</posy>
                            {% include "includes/review_card_header.xml.tpl" %}
                            <control type="textbox">
                                <posx>0</posx>
                                <posy>{{ vscale(80) }}</posy>
                                <!-- 465, not 480: tracks the card's own 520->505 shrink (same 20px
                                     inset on each side). -->
                                <width>465</width>
                                <!-- 120, not 190: room for 4 lines of font10 (23px, ~30px/line -
                                     see the reviewer name/label rows above, which use height=30
                                     per line of this same font). -->
                                <height>{{ vscale(120) }}</height>
                                <font>font10</font>
                                <align>left</align>
                                <textcolor>AAFFFFFF</textcolor>
                                <label>$INFO[ListItem.Property(text)]</label>
                            </control>
                        </control>
                    </control>
                </itemlayout>

                <!-- FOCUSED LAYOUT ####################################### -->
                <focusedlayout width="537">
                    <control type="group">
                        <posx>5</posx>
                        <posy>{{ vscale(61) }}</posy>
                        <control type="image">
                            <posx>3</posx>
                            <posy>{{ vscale(3) }}</posy>
                            <width>505</width>
                            <height>{{ vscale(240) }}</height>
                            <texture>script.plex/masks/ar16x9-mask.png</texture>
                            <colordiffuse>80000000</colordiffuse>
                        </control>
                        <control type="group">
                            <posx>23</posx>
                            <posy>{{ vscale(23) }}</posy>
                            {% include "includes/review_card_header.xml.tpl" %}
                            <control type="textbox">
                                <posx>0</posx>
                                <posy>{{ vscale(80) }}</posy>
                                <width>465</width>
                                <height>{{ vscale(120) }}</height>
                                <font>font10</font>
                                <align>left</align>
                                <textcolor>DDFFFFFF</textcolor>
                                <label>$INFO[ListItem.Property(text)]</label>
                                <autoscroll delay="6000" time="3000" repeat="12000">Control.HasFocus(401)</autoscroll>
                            </control>
                        </control>
                        <!-- Ring-mask focus indicator, not a bordered selected.png overlay - matches how
                             ar16x9 art shows focus elsewhere (script-plex-episodes.xml.tpl's episode
                             cards): the same ring-mask-ar16x9.png diffused over white-square.png and
                             tinted the same orange (FFE9A20D), plain-stretched with no border, sized ~3px
                             larger than the card on every side so the ring traces just outside it. -->
                        <control type="image">
                            <visible>Control.HasFocus(401)</visible>
                            <posx>3</posx>
                            <posy>0</posy>
                            <width>505</width>
                            <height>{{ vscale(246) }}</height>
                            <texture>script.plex/masks/ring-mask-ar16x9.png</texture>
                            <colordiffuse>FFE9A20D</colordiffuse>
                        </control>
                    </control>
                </focusedlayout>
            </control>
        </control>
        <!-- /REVIEWS -->

        <!-- EXTRAS -->
        <control type="group" id="502">
            <visible>Integer.IsGreater(Container(402).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
            <!-- 450, not 360: the art grew from 299x168 to 512x288 on request, so the list's own
                 content now bottoms out around 444 (list posy 18 + item posy 61 + 5 inner padding +
                 360 local content height) - this just needs to cover that, with a little slack, so
                 Related (stacked right after via this grouplist's own itemgap=0) doesn't overlap it. -->
            <height>{{ vscale(453) }}</height>
            <width>1920</width>
            <control type="label">
                <posx>61</posx>
                <posy>0</posy>
                <width>1000</width>
                <height>{{ vscale(80) }}</height>
                <font>font30_title</font>
                <align>left</align>
                <aligny>center</aligny>
                <!-- Matches Episodes'/Seasons' own Extras heading style: font30_title, 66000000 shadow, no
                     uppercase (normalized 2026-09-04, on request) - see the Roles label's own comment
                     above. -->
                <textcolor>FFD2CCCE</textcolor>
                <shadowcolor>66000000</shadowcolor>
                <label>$ADDON[{{ core.addon_id }} 32305]</label>
            </control>
            <control type="fixedlist" id="402">
                <!-- 51, not 0 (width shrunk to match): same sidebar-clearance clip-line fix as the Roles list above - identical margin math (5px inner padding group). -->
                <posx>53</posx>
                <posy>{{ vscale(22) }}</posy>
                <width>1867</width>
                <height>{{ vscale(430) }}</height>
                <onup>401</onup>
                <ondown>403</ondown>
                <onleft condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">9000</onleft>
                <onright condition="String.IsEmpty(Window(10000).Property(script.plex.wrap.rows))">noop</onright>
                <scrolltime>200</scrolltime>
                <orientation>horizontal</orientation>
                {% include "includes/hub_row_focus.xml.tpl" with w=1867 & slot=544 & per=3 %}
                {% include "includes/extras_card_layouts.xml.tpl" with screen="pre_play" & list_id=402 %}
            </control>
        </control>
        <!-- /EXTRAS -->

        {% include "includes/related_hub_row.xml.tpl" with label="RELATED" & group_id=503 & id=403 & up=402 & down=404 & header="Window.Property(related.header)" & first=True %}

        {% include "includes/related_hub_row.xml.tpl" with label="COLLECTION HUB 0" & group_id=504 & id=404 & up=403 & down=405 & header="Window.Property(collection.header.0)" %}

        {% include "includes/related_hub_row.xml.tpl" with label="COLLECTION HUB 1" & group_id=505 & id=405 & up=404 & down=406 & header="Window.Property(collection.header.1)" %}

        {% include "includes/related_hub_row.xml.tpl" with label="COLLECTION HUB 2" & group_id=506 & id=406 & up=405 & header="Window.Property(collection.header.2)" %}
    </control>
</control>
            <!-- PM4K's progress bar (PrePlayWindow.PROGRESS_IMAGE_ID): kept so the window finds it; hidden until the PM4K
                 look shows progress its own way (its Resume button needs PM4K's resume behaviour) -->
            <control type="image" id="250">
                <visible>false</visible>
                <width>1</width>
                <height>8</height>
                <texture>script.plex/white-square.png</texture>
            </control>
{% endblock content %}
