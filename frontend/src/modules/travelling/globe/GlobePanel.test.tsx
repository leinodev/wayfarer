import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { globeOf, makeTrip } from '../testing'
import { GlobePanel, type GlobeController, type GlobeFactory } from './GlobePanel'

function fakeFactory() {
  const controller: GlobeController = {
    setData: vi.fn(),
    zoomBy: vi.fn(),
    rotateBy: vi.fn(),
    reset: vi.fn(),
    dispose: vi.fn(),
  }
  const factory: GlobeFactory = vi.fn(async () => controller)
  return { controller, factory }
}

const trips = globeOf([makeTrip({ title: 'Portugal' }), makeTrip({ title: 'Spain' })]).trips

describe('GlobePanel', () => {
  it('explains when WebGL is missing and offers no globe controls', () => {
    render(<GlobePanel trips={trips} goalPlaces={[]} layer="trips" webgl={false} />)
    expect(screen.getByText(/needs WebGL/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Zoom in' })).not.toBeInTheDocument()
  })

  it('hands data to the globe and drives it from buttons and keys', async () => {
    const user = userEvent.setup()
    const { controller, factory } = fakeFactory()
    const onSelect = vi.fn()
    const view = render(
      <GlobePanel trips={trips} goalPlaces={[]} layer="trips" selectedId={trips[0].id} onSelect={onSelect} webgl createGlobe={factory} />,
    )
    const globe = screen.getByRole('img', { name: 'Globe showing 2 trips' })
    await vi.waitFor(() => expect(controller.setData).toHaveBeenCalled())
    expect(controller.setData).toHaveBeenLastCalledWith({ trips, goalPlaces: [], layer: 'trips', selectedId: trips[0].id })
    expect(factory).toHaveBeenCalledWith(expect.any(HTMLElement), expect.objectContaining({ onSelect }))

    await user.click(screen.getByRole('button', { name: 'Zoom in' }))
    expect(controller.zoomBy).toHaveBeenLastCalledWith(0.8)
    await user.click(screen.getByRole('button', { name: 'Zoom out' }))
    expect(controller.zoomBy).toHaveBeenLastCalledWith(1.25)
    await user.click(screen.getByRole('button', { name: 'Reset view' }))
    expect(controller.reset).toHaveBeenCalledTimes(1)

    globe.focus()
    await user.keyboard('{ArrowLeft}{ArrowUp}+-0')
    expect(controller.rotateBy).toHaveBeenCalledWith(-10, 0)
    expect(controller.rotateBy).toHaveBeenCalledWith(0, 10)
    expect(controller.zoomBy).toHaveBeenCalledTimes(4)
    expect(controller.reset).toHaveBeenCalledTimes(2)

    view.rerender(<GlobePanel trips={trips.slice(1)} goalPlaces={[]} layer="goals" webgl createGlobe={factory} />)
    expect(controller.setData).toHaveBeenLastCalledWith({ trips: trips.slice(1), goalPlaces: [], layer: 'goals', selectedId: null })
    expect(screen.getByRole('img', { name: 'Globe showing 1 trip' })).toBeInTheDocument()

    view.unmount()
    expect(controller.dispose).toHaveBeenCalledTimes(1)
  })

  it('falls back when the globe fails to start', async () => {
    const factory: GlobeFactory = vi.fn(async () => {
      throw new Error('no context')
    })
    render(<GlobePanel trips={trips} goalPlaces={[]} layer="trips" webgl createGlobe={factory} />)
    expect(await screen.findByText(/needs WebGL/)).toBeInTheDocument()
  })

  it('disposes a globe that finishes starting after unmount', async () => {
    let resolve: (c: GlobeController) => void = () => {}
    const { controller } = fakeFactory()
    const factory: GlobeFactory = () => new Promise((r) => (resolve = r))
    const view = render(<GlobePanel trips={trips} goalPlaces={[]} layer="trips" webgl createGlobe={factory} />)
    view.unmount()
    await act(async () => resolve(controller))
    expect(controller.dispose).toHaveBeenCalledTimes(1)
  })
})
