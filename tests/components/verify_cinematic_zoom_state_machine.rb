# frozen_string_literal: true

require 'nokogiri'
require 'json'

puts '=========================================================='
puts 'VERIFYING CINEMATIC ZOOM STATE MACHINE & SEQUENCING (4 SCROLLS)'
puts '=========================================================='

base_dir = File.expand_path('../..', __dir__)
index_html = File.read("#{base_dir}/index.html")
doc = Nokogiri::HTML(index_html)
failures = []

def assert(cond, msg, failures)
  if cond
    puts "  [PASS] #{msg}"
  else
    puts "  [FAIL] #{msg}"
    failures << msg
  end
end

puts "\n1. Photographic Sequence (Exactly 4 Photographs):"
assert(!index_html.include?('05-concert.jpg'), 'Old concert/drummer photo completely removed', failures)
assert(!index_html.include?('05-fruit.jpg'), 'Fruit photo completely removed from zoom sequence', failures)
assert(!index_html.include?('06-dosa.jpg'), 'Dosa photo completely removed from zoom sequence', failures)

# Check all 4 worlds in DOM
world0 = doc.at_css('#zoomWorld0')
world1 = doc.at_css('#zoomWorld1')
world2 = doc.at_css('#zoomWorld2')
world3 = doc.at_css('#zoomWorld3')
world4 = doc.at_css('#zoomWorld4')
world5 = doc.at_css('#zoomWorld5')

assert(world0 && world0.at_css('img.zoom-img-base')['src'].include?('01-wave.jpg'), 'World 0 base is 01-wave.jpg', failures)
assert(world0 && world0.at_css('img.zoom-img-embed')['src'].include?('02-ant.jpg'), 'World 0 embed is 02-ant.jpg', failures)

assert(world1 && world1.at_css('img.zoom-img-base')['src'].include?('02-ant.jpg'), 'World 1 base is 02-ant.jpg', failures)
assert(world1 && world1.at_css('img.zoom-img-embed')['src'].include?('03-water.jpg'), 'World 1 embed is 03-water.jpg', failures)

assert(world2 && world2.at_css('img.zoom-img-base')['src'].include?('03-water.jpg'), 'World 2 base is 03-water.jpg', failures)
assert(world2 && world2.at_css('img.zoom-img-embed')['src'].include?('04-moon.jpg'), 'World 2 embed is 04-moon.jpg', failures)

assert(world3 && world3.at_css('img.zoom-img-base')['src'].include?('04-moon.jpg'), 'World 3 base is 04-moon.jpg', failures)
assert(world3 && world3.at_css('.zoom-embed-frame').nil?, 'World 3 has no embedded child (pure Moon dissolving to hero)', failures)

assert(world4.nil?, 'World 4 (Fruit) completely removed from DOM', failures)
assert(world5.nil?, 'World 5 (Dosa) completely removed from DOM', failures)

puts "\n2. Header Dark Soil Brown & Canvas Confinement:"
assert(index_html.include?('var(--hero-bg-chocolate, #281309)') && index_html.include?('.home-header'), 'Header styled with solid dark soil brown #281309', failures)
assert(index_html.include?('top: var(--header-height, 75px)') && index_html.include?('calc(100% - var(--header-height, 75px))'), 'Hero stage container confined below header divider', failures)
assert(index_html.include?('function updateHeaderMetrics()'), 'updateHeaderMetrics dynamically measures header height', failures)

puts "\n3. Discrete State Machine & Sequencing (States 0..5):"
assert(index_html.include?('let currentState = 0'), 'currentState discrete state tracker initialized', failures)
assert(index_html.include?('function goToState(targetState)'), 'goToState discrete state transition function implemented', failures)
assert(index_html.include?('function easeInOutCubic(x)'), 'Cinematic easeInOutCubic curve implemented', failures)
assert(index_html.include?('isCooldown = true') && index_html.include?('cooldownTimer = setTimeout'), 'Momentum debouncing cooldown buffer implemented', failures)
assert(index_html.include?("window.addEventListener('wheel', handleNavigationWheel, { passive: false })"), 'Passive: false wheel listener for deterministic scroll interception', failures)
assert(index_html.include?("e.key === 'ArrowDown'") && index_html.include?("e.key === 'ArrowUp'"), 'Keyboard arrow key navigation supported', failures)
assert(index_html.include?("window.addEventListener('touchstart'") && index_html.include?("window.addEventListener('touchend'"), 'Touch swipe gesture navigation supported', failures)

puts "\n4. Hero Statement & Scroll Indicator (State 4):"
assert(index_html.include?('startScrollIndicatorTimer()') && index_html.include?('3000'), '3-second delay on State 4 before showing scroll indicator', failures)
assert(!index_html.include?('5000') || !index_html.include?('hasAutoScrolledToSections'), 'No 5-second automatic jump to sections', failures)
assert(index_html.include?('function transitionToSectionsStage()'), 'transitionToSectionsStage handles deliberate 5th scroll to Let\'s Connect', failures)
assert(index_html.include?('function resetHeroToInitialComposition()'), 'Deterministic reset to State 0 implemented', failures)

puts "\n5. Optical Fisheye Lens Sampling Correction:"
assert(!index_html.include?('secRect.top <= 10'), 'Legacy split mirror toggle removed', failures)
assert(index_html.include?('.fisheye-mirror-page-root'), 'Unified mirror root wrapper implemented', failures)
assert(index_html.include?('(halfSize - (lensX + scrollX) * M)'), 'Unified document coordinate sampling (scrollX + scrollY) matching FisheyeCursor', failures)

puts "\n6. Static HTML Pinning & First Scroll Reliability:"
assert(index_html.include?('<html lang="en" class="is-hero-pinned">'), 'Static html has is-hero-pinned class', failures)
assert(index_html.include?('<body class="is-hero-pinned">'), 'Static body has is-hero-pinned class', failures)
assert(index_html.include?("history.scrollRestoration = 'manual'"), 'scrollRestoration set to manual early in head', failures)
assert(index_html.include?('e.deltaMode === 1'), 'Mouse wheel deltaMode 1 line scaling normalized', failures)
assert(index_html.include?('WHEEL_THRESHOLD = 18'), 'Responsive WHEEL_THRESHOLD (18px) for immediate first scroll trigger', failures)

puts "\n7. Dynamic Bidirectional Camera & Mid-Transition Reversal:"
assert(index_html.include?('TRANSITION_STATE = {'), 'TRANSITION_STATE enum defined for forward/reverse tracking', failures)
assert(index_html.include?('function reverseCurrentTransition()'), 'reverseCurrentTransition() implemented for smooth mid-flight turnaround', failures)
assert(index_html.include?('function startTransition(targetState)'), 'startTransition() handles forward and backward animations', failures)
assert(index_html.include?('cooldownUntil = performance.now() + 250'), 'cooldownUntil buffer prevents trackpad inertia from skipping photos', failures)

puts "\n8. Photographic Camouflage Positioning & Tonal Grading:"
world0_frame = world0.at_css('.zoom-embed-frame')
world1_frame = world1.at_css('.zoom-embed-frame')
assert(world0_frame && world0_frame['style'].include?('64.0%') && world0_frame['style'].include?('52.8%'), 'World 0 embed in wave curl shadow (64.0%, 52.8%)', failures)
assert(world1_frame && world1_frame['style'].include?('39.5%') && world1_frame['style'].include?('62.8%'), 'World 1 embed in organic branch node (39.5%, 62.8%)', failures)
assert(index_html.include?('.zoom-world-0 .zoom-embed-mask') && index_html.include?('saturate(0.85) brightness(0.92) contrast(1.08)'), 'World 0 camouflage color filter applied', failures)
assert(index_html.include?('.zoom-world-1 .zoom-embed-mask') && index_html.include?('brightness(0.92) contrast(1.10) saturate(0.90)'), 'World 1 camouflage color filter applied', failures)

puts "\n=========================================================="
if failures.empty?
  puts 'ALL CINEMATIC ZOOM STATE MACHINE TESTS PASSED! (100%)'
else
  puts "FAILURES: #{failures.length}"
  exit 1
end
puts '=========================================================='

